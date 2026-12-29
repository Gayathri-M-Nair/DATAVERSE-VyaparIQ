"""Load, validate and clean a sales CSV. Every correction is recorded in a QualityReport."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
BUNDLED_SALES = DATA_DIR / "sales_dataset.csv"

# canonical name -> accepted headers (compared lower-case, alphanumerics only)
ALIASES = {
    "order_id": ["orderid", "invoiceno", "invoiceid", "billno", "transactionid"],
    "date": ["orderdate", "date", "invoicedate", "transactiondate"],
    "product": ["product", "productname", "item", "itemname"],
    "quantity": ["quantity", "qty", "units", "unitssold"],
    "sales": ["sales", "revenue", "amount", "totalamount", "netsales"],
    "profit": ["profit", "grossprofit"],
    "category": ["category", "productcategory"],
    "region": ["region", "area", "zone"],
    "discount": ["discount", "discountrate"],
    "segment": ["customersegment", "segment", "customertype"],
    "customer_id": ["customerid", "custid", "customercode", "customername", "customer", "clientname"],
}
REQUIRED = ["order_id", "date", "product", "quantity", "sales", "profit"]
OPTIONAL_TEXT = ["category", "region", "segment"]
DATE_FORMATS = ["%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%m/%d/%Y", "%m-%d-%Y",
                "%d-%b-%Y", "%Y-%m-%d %H:%M:%S"]


NOT_A_CUSTOMER = {"", "na", "n/a", "nan", "none", "null", "unknown", "guest", "walk-in", "walkin", "walk in", "cash", "-"}


class DataError(ValueError):
    """The file cannot be used; the message is safe to show to the user."""


@dataclass
class QualityReport:
    raw_rows: int = 0
    clean_rows: int = 0
    duplicates_removed: int = 0
    repeated_order_ids: int = 0
    invalid_rows: int = 0
    missing: dict = field(default_factory=dict)
    bulk_orders: list = field(default_factory=list)
    date_format: str = ""
    absent_columns: list = field(default_factory=list)
    columns: list = field(default_factory=list)      # headers as they appear in the file
    customer_field: str | None = None                # the header that identifies a customer, if any


def _norm(name) -> str:
    return "".join(c for c in str(name).lower() if c.isalnum())


def _parse_dates(s: pd.Series) -> tuple[pd.Series, str]:
    """Pick the single format that parses most rows, so day and month are never mixed."""
    text = s.astype("string").str.strip()
    parsed = {f: pd.to_datetime(text, format=f, errors="coerce") for f in DATE_FORMATS}
    best = max(DATE_FORMATS, key=lambda f: parsed[f].notna().sum())
    return parsed[best], best


def _number(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float)
    text = s.astype("string").str.replace(r"[,\s₹$€£%]", "", regex=True)
    return pd.to_numeric(text, errors="coerce").astype(float)


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, QualityReport]:
    rep = QualityReport(raw_rows=len(raw), columns=[str(c) for c in raw.columns])
    lookup = {_norm(c): c for c in raw.columns}
    rename = {}
    for canon, names in ALIASES.items():
        hit = next((lookup[n] for n in names if n in lookup), None)
        if hit is not None:
            rename[hit] = canon
    df = raw[list(rename)].rename(columns=rename).copy()
    rep.customer_field = next((str(k) for k, v in rename.items() if v == "customer_id"), None)
    missing_cols = [c for c in REQUIRED if c not in df]
    if missing_cols:
        raise DataError("Missing required column(s): " + ", ".join(missing_cols)
                        + ". Expected headers like: Order ID, Order Date, Product, Quantity, Sales, Profit.")
    rep.absent_columns = [c for c in ALIASES if c not in df]
    rep.missing = {c: int(n) for c, n in df.isna().sum().items() if n}

    before = len(df)
    df = df.drop_duplicates()
    rep.duplicates_removed = before - len(df)
    # The same order id on *different* rows is normal (multi-line bills): keep, but report.
    rep.repeated_order_ids = int(df["order_id"].duplicated().sum())

    df["date"], rep.date_format = _parse_dates(df["date"])
    for c in ["quantity", "sales", "profit"]:
        df[c] = _number(df[c])
    if "discount" in df:
        df["discount"] = _number(df["discount"])
        if df["discount"].max() > 1:  # given as percentages
            df["discount"] = df["discount"] / 100
    else:
        df["discount"] = np.nan
    for c in OPTIONAL_TEXT:
        if c not in df:
            df[c] = "Not provided"
        df[c] = df[c].astype("string").str.strip().fillna("Unknown").astype(object)
    df["product"] = df["product"].astype("string").str.strip().astype(object)

    if "customer_id" in df:
        # Blank and placeholder entries are not people: leave them out rather than group them as one customer.
        ids = df["customer_id"].astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
        df["customer_id"] = ids.mask(ids.str.lower().isin(NOT_A_CUSTOMER)).astype(object)

    ok = (df[["date", "product", "quantity", "sales", "profit"]].notna().all(axis=1)
          & (df["quantity"] > 0) & (df["sales"] > 0))
    rep.invalid_rows = int((~ok).sum())
    df = df[ok].sort_values("date").reset_index(drop=True)
    if df.empty:
        raise DataError("No usable rows were left after checking dates, quantities and sales.")

    df["month"] = df["date"].dt.to_period("M").dt.to_timestamp()
    df["margin"] = df["profit"] / df["sales"]
    q1, q3 = df["quantity"].quantile([0.25, 0.75])
    limit = q3 + 3 * max(q3 - q1, 1)
    df["bulk"] = df["quantity"] > limit
    rep.bulk_orders = [
        {"order_id": str(r.order_id), "product": r.product, "quantity": float(r.quantity),
         "sales": float(r.sales), "margin_pct": round(r.margin * 100, 1), "month": f"{r.date:%b %Y}"}
        for r in df[df["bulk"]].itertuples()
    ]
    rep.clean_rows = len(df)
    return df, rep


def load_sales(source=BUNDLED_SALES) -> tuple[pd.DataFrame, QualityReport]:
    try:
        raw = pd.read_csv(source)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as e:
        raise DataError(f"This file could not be read as a CSV ({e}).") from e
    return clean(raw)
