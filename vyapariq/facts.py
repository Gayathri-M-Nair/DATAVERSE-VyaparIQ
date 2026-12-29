"""One facts dictionary built from every module. The advisor may only use what is in here."""
from __future__ import annotations

import math

import pandas as pd

from . import analytics as an


def _clean(x):
    """Round floats and make everything JSON-safe."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float):
        return None if math.isnan(x) or math.isinf(x) else round(x, 2)
    return x


def _records(df: pd.DataFrame, cols: list[str], n: int | None = None) -> list[dict]:
    d = df if n is None else df.head(n)
    return d.reset_index()[[d.index.name or "index"] + cols].to_dict("records")


def build(profile: dict, df, quality, sales_fc, profit_fc, demand, stock,
          segments, rfm_stats, market: dict | None) -> dict:
    prod = an.breakdown(df, "product")
    full = an.complete_months(df)
    last = full["month"].max()
    disc = an.discount_effect(df)
    f = {
        "business": {"name": profile["name"], "industry": profile["industry"], "location": profile["place"],
                     "currency_label": profile["currency"]},
        "period": {"from": f"{df['date'].min():%d %b %Y}", "to": f"{df['date'].max():%d %b %Y}"},
        "totals": an.kpis(df),
        "data_notes": {"duplicates_removed": quality.duplicates_removed, "bulk_orders": quality.bulk_orders,
                       "missing_values": quality.missing,
                       "limits": "Profit is order-level profit, not net profit after rent, salaries or tax."},
        "latest_month_change": an.explain_change(full, last),
        "most_recent_profit_fall": an.latest_decline(full),
        "products_by_profit": _records(prod, ["sales", "profit", "units", "margin_pct"]),
        "categories": _records(an.breakdown(df, "category"), ["sales", "profit", "margin_pct", "profit_share_pct"]),
        "regions": _records(an.breakdown(df, "region"), ["sales", "profit", "margin_pct"]),
        "customer_segments": _records(segments, ["orders", "sales", "profit", "margin_pct", "avg_order", "avg_discount_pct"]),
        "customer_retention": rfm_stats or "Not available: the sales data has no customer ID or name.",
    }
    if disc:
        f["discounts"] = {k: disc[k] for k in ("margin_points_per_10pct_discount", "r2", "cap_pct", "orders_over_cap",
                                               "sales_over_cap", "estimated_profit_gain_if_capped")}
        f["discounts"]["note"] = "Estimate assumes the same sales would have happened with smaller discounts."
    for key, fc in (("sales_forecast", sales_fc), ("profit_forecast", profit_fc)):
        if fc is not None:
            f[key] = {"model": fc.best, "typical_error_pct": fc.scores.loc[fc.best, "WAPE %"],
                      "months": [{"month": f"{i:%b %Y}", "forecast": r.forecast, "low": r.low, "high": r.high}
                                 for i, r in zip(fc.future.index, fc.future.itertuples())]}
    if demand is not None:
        f["product_demand_forecast"] = {
            "model": demand.best, "typical_error_pct": demand.scores.loc[demand.best, "WAPE %"],
            "next_3_months_units": demand.future.sum(axis=1).round(1).sort_values(ascending=False).to_dict()}
    if stock is not None:
        cols = ["stock_on_hand", "on_order", "reorder_point", "reorder_qty", "reorder_cost", "days_cover", "excess_units", "excess_value"]
        own = stock[stock["is_own"]]  # sample values stop here
        f["inventory"] = {"products_entered_by_owner": len(own), "products_without_real_stock_data": sorted(stock.index[~stock["is_own"]]),
                          "restock": _records(own[own["reorder_qty"] > 0], ["status"] + cols),
                          "overstock": _records(own[own["status"] == "Overstock"], cols)}
    if market["is_real"]:  # fictional shops stop here
        f["local_market"] = {"available": True, "source": market["source_label"], "competition": market["competition"],
                             "opportunities": market["opportunities"].to_dict("records"), "review_themes": market["themes"].to_dict(),
                             "note": "Maps can miss shops; 'none mapped' does not prove none exist."}
    else:
        f["local_market"] = {"available": False, "reason": "No real competitor data has been loaded for this location."}
    f = _clean(f)
    f["recommended_actions"] = actions(f)
    return f


def money(f: dict, x) -> str:
    return f"{f['business']['currency_label']}{x:,.0f}"


def actions(f: dict) -> list[dict]:
    """Ranked next steps. Every figure is read from the facts."""
    out = []
    inv = f.get("inventory") or {"restock": [], "overstock": [], "products_entered_by_owner": 0}
    if inv["restock"]:
        names = ", ".join(f"{r['product']} ({r['reorder_qty']:.0f})" for r in inv["restock"])
        cost = sum(r["reorder_cost"] or 0 for r in inv["restock"])
        out.append({"area": "Inventory", "title": f"Restock {len(inv['restock'])} {'product' if len(inv['restock']) == 1 else 'products'}",
                    "detail": f"Order {names}. Estimated cost {money(f, cost)}, from past unit costs."})
    d = f.get("discounts")
    if d and d["margin_points_per_10pct_discount"] < 0 and d["orders_over_cap"]:
        out.append({"area": "Pricing", "title": f"Cap routine discounts at {d['cap_pct']:.0f}%",
                    "detail": f"{d['orders_over_cap']} orders went above that. Every 10 points of discount goes with about "
                              f"{abs(d['margin_points_per_10pct_discount']):.1f} points less margin. Capping could have added about "
                              f"{money(f, d['estimated_profit_gain_if_capped'])}, if those sales had still happened."})
    for b in f["data_notes"]["bulk_orders"][:1]:
        if b["margin_pct"] < f["totals"]["margin_pct"] / 2:
            out.append({"area": "Pricing", "title": "Set a minimum margin for bulk orders",
                        "detail": f"{b['order_id']} ({b['quantity']:.0f} × {b['product']}, {b['month']}) earned {b['margin_pct']}% "
                                  f"against {f['totals']['margin_pct']:.1f}% overall."})
    if inv["overstock"]:
        val = sum(r["excess_value"] or 0 for r in inv["overstock"])
        out.append({"area": "Inventory", "title": "Clear slow stock",
                    "detail": f"{', '.join(r['product'] for r in inv['overstock'])}: about {money(f, val)} of excess stock at cost."})
    mk = f["local_market"]
    if mk["available"] and not mk["competition"]["low_coverage"]:
        opp = next((o for o in mk["opportunities"] if o["own_category"] and o["nearby"] <= 2), None)
        if opp:
            seen = "No shops" if opp["nearby"] == 0 else f"Only {opp['nearby']} {'shop' if opp['nearby'] == 1 else 'shops'}"
            out.append({"area": "Local market", "title": f"Promote {opp['own_category']} locally",
                        "detail": f"{seen} mapped within {mk['competition']['radius_m'] / 1000:g} km, and you earn "
                                  f"{opp['own_margin_pct']:.1f}% margin on it. Visit the area to confirm before investing."})
    if not inv["products_entered_by_owner"]:
        out.append({"area": "Inventory", "title": "Enter your real stock levels",
                    "detail": "No stock has been entered, so restocking advice is switched off. Add it on the Inventory page."})
    return out
