"""Stock status and reorder quantities. Stock levels come from a separate file, never from sales data."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import DATA_DIR, DataError
from .forecast import DemandForecast

DEMO_INVENTORY = DATA_DIR / "demo" / "inventory_demo.csv"
SERVICE_Z = {"90%": 1.28, "95%": 1.645, "98%": 2.05}


SAMPLE, OWN = "Sample", "Yours"
COLUMNS = ["product", "stock_on_hand", "on_order", "reorder_threshold", "lead_time_days", "stock_source", "lead_source"]


def read_inventory(source, origin: str = OWN) -> pd.DataFrame:
    """Read a stock file. Saved files carry their own source columns; anything else is `origin`."""
    try:
        inv = pd.read_csv(source, comment="#")
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as e:
        raise DataError(f"The inventory file could not be read ({e}).") from e
    inv.columns = [str(c).strip().lower().replace(" ", "_") for c in inv.columns]
    if {"product", "stock_on_hand", "lead_time_days"} - set(inv.columns):
        raise DataError("Inventory file needs the columns: product, stock_on_hand, lead_time_days.")
    return check(inv, origin)


def check(inv: pd.DataFrame, origin: str = OWN) -> pd.DataFrame:
    inv = inv.copy()
    inv["product"] = inv["product"].astype(str).str.strip()
    for c in ["stock_on_hand", "on_order", "reorder_threshold", "lead_time_days"]:
        inv[c] = pd.to_numeric(inv[c], errors="coerce").astype(float) if c in inv else np.nan
    inv["on_order"] = inv["on_order"].fillna(0)
    need = inv[["stock_on_hand", "lead_time_days"]]
    inv = inv[~need.isna().all(axis=1)].copy()  # rows left blank in the template
    nums = inv[["stock_on_hand", "on_order", "reorder_threshold", "lead_time_days"]]
    bad = inv[["stock_on_hand", "lead_time_days"]].isna().any(axis=1) | (nums < 0).any(axis=1)
    if bad.any():
        raise DataError("Stock and lead time are both needed, as numbers of 0 or more. Check: " + ", ".join(inv.loc[bad, "product"].head(5)))
    if inv["product"].duplicated().any():
        raise DataError("Each product may appear only once in the inventory file.")
    for c in ["stock_source", "lead_source"]:
        inv[c] = inv[c].where(inv[c].isin([SAMPLE, OWN]), origin) if c in inv else origin
    return inv[COLUMNS].reset_index(drop=True)


def sample_inventory() -> pd.DataFrame:
    return read_inventory(DEMO_INVENTORY, SAMPLE)


def for_editing(inv: pd.DataFrame | None, products) -> pd.DataFrame:
    """The saved rows, plus a blank row for each product that has no stock data yet."""
    inv = pd.DataFrame(columns=COLUMNS) if inv is None else inv
    blank = pd.DataFrame({"product": sorted(set(products) - set(inv["product"]))}).reindex(columns=COLUMNS)
    blank[["stock_source", "lead_source"]] = "Not entered"
    parts = [d for d in (inv, blank) if len(d)]
    return pd.concat(parts, ignore_index=True) if parts else inv


def apply_edits(before: pd.DataFrame, after: pd.DataFrame, confirmed: pd.Series) -> pd.DataFrame:
    """Mark a value as the owner's only if they changed it, or ticked the row to confirm it."""
    out = after.copy()

    def changed(c):
        a, b = pd.to_numeric(before[c], errors="coerce"), pd.to_numeric(after[c], errors="coerce")
        return ~((a == b) | (a.isna() & b.isna()))
    confirmed = confirmed.fillna(False).astype(bool)
    out["stock_source"] = before["stock_source"].mask(changed("stock_on_hand") | changed("on_order") | confirmed, OWN)
    out["lead_source"] = before["lead_source"].mask(changed("lead_time_days") | confirmed, OWN)
    return check(out)


def analyse(df: pd.DataFrame, inv: pd.DataFrame, demand: DemandForecast | None,
            service: str = "95%", review_days: int = 30, overstock_days: int = 120) -> pd.DataFrame:
    base = df[~df["bulk"]]
    days = pd.date_range(df["date"].min(), df["date"].max())
    daily = (base.pivot_table(index="date", columns="product", values="quantity", aggfunc="sum", fill_value=0)
             .reindex(days, fill_value=0))
    # Unit cost is implied by the data: (sales - profit) / quantity.
    g = base.groupby("product")[["sales", "profit", "quantity"]].sum()
    cost = (g["sales"] - g["profit"]) / g["quantity"]

    out = inv.set_index("product").copy()
    if demand is not None:
        horizon_days = sum(c.days_in_month for c in demand.future.columns)
        rate = demand.future.sum(axis=1) / horizon_days
    else:
        rate = daily.mean()
    out["daily_demand"] = rate.reindex(out.index)
    sigma = daily.std().reindex(out.index)
    out["unit_cost"] = cost.reindex(out.index)
    lt, d = out["lead_time_days"], out["daily_demand"]
    out["safety_stock"] = np.ceil(SERVICE_Z[service] * sigma * np.sqrt(lt))
    out["reorder_point"] = np.ceil(d * lt + out["safety_stock"])
    out["calculated_reorder_point"] = out["reorder_point"]
    out["reorder_point"] = out["reorder_threshold"].fillna(out["reorder_point"])  # the owner's own threshold wins
    target = np.maximum(np.ceil(d * (lt + review_days) + out["safety_stock"]), out["reorder_point"])
    position = out["stock_on_hand"] + out["on_order"]
    out["days_cover"] = np.where(d > 0, out["stock_on_hand"] / d.where(d > 0), np.inf)
    need = position <= out["reorder_point"]
    out["reorder_qty"] = np.where(need, np.clip(target - position, 0, None), 0)
    over = (out["days_cover"] > overstock_days) & (position > target)
    out["excess_units"] = np.where(over, position - target, 0)
    out["excess_value"] = out["excess_units"] * out["unit_cost"]
    out["reorder_cost"] = out["reorder_qty"] * out["unit_cost"]
    out["is_own"] = (out["stock_source"] == OWN) & (out["lead_source"] == OWN)
    out["status"] = np.select(
        [d.isna(), out["stock_on_hand"] <= 0, need, over],
        ["No sales history", "Out of stock", "Low stock", "Overstock"], "Healthy")
    unknown = d.isna()
    out.loc[unknown, ["reorder_qty", "excess_units", "excess_value", "reorder_cost"]] = 0
    order = {"Out of stock": 0, "Low stock": 1, "Overstock": 2, "Healthy": 3, "No sales history": 4}
    return out.sort_values(["status", "days_cover"], key=lambda s: s.map(order) if s.name == "status" else s)
