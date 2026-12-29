"""Business performance: KPIs, breakdowns, profit-change explanation, discount effect."""
from __future__ import annotations

import numpy as np
import pandas as pd


def kpis(df: pd.DataFrame) -> dict:
    sales, profit = df["sales"].sum(), df["profit"].sum()
    orders = df["order_id"].nunique()
    return {"revenue": float(sales), "profit": float(profit),
            "margin_pct": float(profit / sales * 100) if sales else 0.0,
            "orders": int(orders), "units": float(df["quantity"].sum()),
            "avg_order": float(sales / orders) if orders else 0.0}


def monthly(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("month").agg(sales=("sales", "sum"), profit=("profit", "sum"),
                                units=("quantity", "sum"), orders=("order_id", "nunique"))
    g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="MS"), fill_value=0)
    g.index.name = "month"
    g["margin_pct"] = np.where(g["sales"] > 0, g["profit"] / g["sales"].where(g["sales"] > 0) * 100, np.nan)
    return g


def last_month_complete(df: pd.DataFrame) -> bool:
    """A month counts as complete when its last order falls about as late as in earlier months."""
    last_days = df.groupby("month")["date"].max().dt.day
    return len(last_days) < 2 or last_days.iloc[-1] >= last_days.iloc[:-1].median() - 3


def complete_months(df: pd.DataFrame) -> pd.DataFrame:
    """Leave out a month still in progress, so it isn't compared with full months."""
    return df if last_month_complete(df) else df[df["month"] < df["month"].max()]


def breakdown(df: pd.DataFrame, by: str) -> pd.DataFrame:
    g = df.groupby(by).agg(sales=("sales", "sum"), profit=("profit", "sum"),
                           units=("quantity", "sum"), orders=("order_id", "nunique"))
    g["margin_pct"] = g["profit"] / g["sales"] * 100
    g["profit_share_pct"] = g["profit"] / g["profit"].sum() * 100
    return g.sort_values("profit", ascending=False)


def explain_change(df: pd.DataFrame, month: pd.Timestamp) -> dict | None:
    """Split a month-on-month profit change into a sales effect and a margin effect.

    change = (S1-S0)*m0 + S1*(m1-m0), an exact identity.
    """
    m = monthly(df)
    prev = month - pd.DateOffset(months=1)
    if month not in m.index or prev not in m.index:
        return None
    a, b = m.loc[prev], m.loc[month]
    if a["sales"] <= 0 or b["sales"] <= 0:
        return None
    m0, m1 = a["profit"] / a["sales"], b["profit"] / b["sales"]
    p0 = df[df["month"] == prev].groupby("product")["profit"].sum()
    p1 = df[df["month"] == month].groupby("product")["profit"].sum()
    delta = p1.sub(p0, fill_value=0).sort_values()
    top = df[df["month"] == month].nlargest(1, "sales").iloc[0]
    change = b["profit"] - a["profit"]
    return {
        "month": f"{month:%b %Y}", "previous_month": f"{prev:%b %Y}",
        "profit": float(b["profit"]), "previous_profit": float(a["profit"]),
        "change": float(change),
        "change_pct": float(change / a["profit"] * 100) if a["profit"] > 0 else None,
        "sales": float(b["sales"]), "previous_sales": float(a["sales"]),
        "sales_effect": float((b["sales"] - a["sales"]) * m0),
        "margin_effect": float(b["sales"] * (m1 - m0)),
        "margin_pct": float(m1 * 100), "previous_margin_pct": float(m0 * 100),
        "avg_discount_pct": _pct(df[df["month"] == month]["discount"].mean()),
        "previous_avg_discount_pct": _pct(df[df["month"] == prev]["discount"].mean()),
        "largest_product_drops": {k: float(v) for k, v in delta[delta < 0].head(3).items()},
        "largest_product_gains": {k: float(v) for k, v in delta[delta > 0].tail(3)[::-1].items()},
        "largest_order": {"order_id": str(top["order_id"]), "product": top["product"],
                          "quantity": float(top["quantity"]), "sales": float(top["sales"]),
                          "margin_pct": float(top["margin"] * 100)},
    }


def _pct(x) -> float | None:
    return None if pd.isna(x) else float(x * 100)


def latest_decline(df: pd.DataFrame) -> dict | None:
    m = monthly(df)["profit"].diff()
    falls = m[m < 0]
    return explain_change(df, falls.index[-1]) if len(falls) else None


def discount_effect(df: pd.DataFrame, cap: float = 0.10) -> dict | None:
    """Linear fit of order margin on discount. Bulk orders and unknown discounts are left out."""
    d = df[df["discount"].notna() & ~df["bulk"]]
    if len(d) < 20 or d["discount"].nunique() < 3:
        return None
    slope, intercept = np.polyfit(d["discount"], d["margin"], 1)
    r2 = float(np.corrcoef(d["discount"], d["margin"])[0, 1] ** 2)
    over = d[d["discount"] > cap]
    gain = float((over["sales"] * -slope * (over["discount"] - cap)).sum())
    shown = d["discount"] if d["discount"].nunique() <= 8 else (d["discount"] / 0.05).round() * 0.05
    levels = d.groupby(shown.round(2)).agg(orders=("sales", "size"), sales=("sales", "sum"), profit=("profit", "sum"))
    levels["margin_pct"] = levels["profit"] / levels["sales"] * 100
    return {"margin_points_per_10pct_discount": float(slope * 10), "r2": r2, "intercept": float(intercept),
            "slope": float(slope), "cap_pct": cap * 100, "orders_over_cap": int(len(over)),
            "sales_over_cap": float(over["sales"].sum()),
            "estimated_profit_gain_if_capped": max(gain, 0.0), "levels": levels}
