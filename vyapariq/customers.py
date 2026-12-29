"""Customer views. RFM and retention need a customer id; without one, only segment and order-type views exist."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler


def has_customers(df: pd.DataFrame) -> bool:
    return "customer_id" in df and df["customer_id"].notna().any()


def segment_profile(df: pd.DataFrame) -> pd.DataFrame:
    end = df["date"].max()
    g = df.groupby("segment").agg(
        orders=("order_id", "nunique"), sales=("sales", "sum"), profit=("profit", "sum"),
        units=("quantity", "sum"), avg_discount=("discount", "mean"), last_order=("date", "max"))
    g["units_per_order"] = g.pop("units") / g["orders"]
    g["avg_order"] = g["sales"] / g["orders"]
    g["margin_pct"] = g["profit"] / g["sales"] * 100
    g["avg_discount_pct"] = g.pop("avg_discount") * 100
    g["days_since_last_order"] = (end - g.pop("last_order")).dt.days
    fav = df.groupby(["segment", "category"])["sales"].sum().reset_index()
    g["top_category"] = fav.sort_values("sales").groupby("segment")["category"].last()
    return g.sort_values("sales", ascending=False)


def order_types(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, float] | None:
    """K-Means on orders (not customers). k is chosen by silhouette score."""
    d = df[df["discount"].notna() & ~df["bulk"]].copy()
    if len(d) < 30:
        return None
    X = StandardScaler().fit_transform(np.column_stack([np.log(d["sales"]), d["quantity"], d["discount"], d["margin"]]))
    best = None
    for k in range(2, 6):
        lab = KMeans(k, n_init=10, random_state=42).fit_predict(X)
        s = silhouette_score(X, lab)
        if best is None or s > best[0]:
            best = (s, lab)
    d["cluster"] = best[1]
    p = d.groupby("cluster").agg(orders=("sales", "size"), avg_sales=("sales", "mean"), avg_units=("quantity", "mean"),
                                 discount_pct=("discount", lambda x: x.mean() * 100),
                                 margin_pct=("margin", lambda x: x.mean() * 100), profit=("profit", "sum"))
    mid = d[["sales", "quantity", "discount"]].mean()

    def name(r):
        size = "Large" if r.avg_sales >= mid["sales"] else "Small"
        disc = "discounted" if r.discount_pct / 100 >= mid["discount"] else "full-price"
        return f"{size}, {disc}"
    p["type"] = [name(r) for r in p.itertuples()]
    dup = p["type"].duplicated(keep=False)
    p["type"] = [f"{t} ({u:.0f} units)" if x else t for t, u, x in zip(p["type"], p["avg_units"], dup)]
    d["type"] = d["cluster"].map(p["type"])
    return d, p.set_index("type").sort_values("profit", ascending=False), float(best[0])


def _score(s: pd.Series, reverse=False) -> pd.Series:
    r = s.rank(method="average", pct=True, ascending=not reverse)
    return np.ceil(r * 5).clip(1, 5).astype(int)


def rfm(df: pd.DataFrame) -> tuple[pd.DataFrame, dict] | None:
    if not has_customers(df):
        return None
    d = df[df["customer_id"].notna()]
    end = d["date"].max()
    t = d.groupby("customer_id").agg(last=("date", "max"), frequency=("order_id", "nunique"), monetary=("sales", "sum"))
    t["recency_days"] = (end - t.pop("last")).dt.days
    t["R"], t["F"], t["M"] = _score(t["recency_days"], reverse=True), _score(t["frequency"]), _score(t["monetary"])
    t["group"] = np.select(
        [(t.R >= 4) & (t.F >= 4), (t.R >= 3) & (t.F >= 3), (t.R >= 4), (t.R <= 2) & (t.F >= 3)],
        ["Champions", "Loyal", "Recent", "At risk"], "Lapsed or occasional")
    stats = {"customers": len(t), "repeat_rate_pct": float((t.frequency > 1).mean() * 100),
             "active_90d_pct": float((t.recency_days <= 90).mean() * 100),
             "at_risk": int((t.group == "At risk").sum())}
    return t.sort_values("monetary", ascending=False), stats
