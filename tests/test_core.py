import io
import json

import numpy as np
import pandas as pd
import pytest

from vyapariq import advisor, analytics as an, customers as cu, data, facts, forecast as fc, inventory as iv, market as mk


@pytest.fixture(scope="module")
def loaded():
    return data.load_sales()


@pytest.fixture(scope="module")
def df(loaded):
    return loaded[0]


SHOPS = {"elements": [{"type": "node", "id": i, "lat": 18.52 + i / 1000, "lon": 73.85, "tags": {"shop": t, "name": f"Shop {i}"}}
                      for i, t in enumerate(["convenience", "supermarket", "convenience", "bakery", "electronics", "electronics"], 1)]}


def as_market(df, source):
    c = mk.load_demo(18.52, 73.85, 1500) if source == "demo" else mk.parse_overpass(SHOPS, 18.52, 73.85)
    return {"source_label": mk.SOURCES[source], "is_real": source != "demo", "competition": mk.competition(c, 1500),
            "opportunities": mk.opportunities(c, an.breakdown(df, "category")), "themes": mk.review_themes(c)}


def make_facts(loaded, inv, source):
    df, q = loaded
    demand = fc.product_demand(df)
    return facts.build({"name": "Shop", "industry": "Retail", "place": "Pune", "currency": "₹"}, df, q, fc.sales_forecast(df),
                       fc.sales_forecast(df, "profit"), demand, iv.analyse(df, inv, demand), cu.segment_profile(df), None, as_market(df, source))


@pytest.fixture(scope="module")
def all_facts(loaded):
    inv = iv.sample_inventory()
    inv.loc[inv["product"].isin(["Desk", "Notebook"]), ["stock_source", "lead_source"]] = iv.OWN
    return make_facts(loaded, inv, "live")


@pytest.fixture(scope="module")
def sample_facts(loaded):
    return make_facts(loaded, iv.sample_inventory(), "demo")


def test_cleaning_matches_source(loaded):
    df, q = loaded
    assert (q.raw_rows, q.clean_rows, q.duplicates_removed, q.missing) == (121, 120, 1, {"discount": 1})
    assert [b["order_id"] for b in q.bulk_orders] == ["ORD-1108"]
    assert df["sales"].sum() == pytest.approx(287434.50)
    assert df["profit"].sum() == pytest.approx(47915.14)
    assert df["date"].min() == pd.Timestamp("2026-01-02")   # day-first, not month-first
    assert df["discount"].isna().sum() == 1                  # not imputed


def test_alternative_schema_and_bad_rows():
    csv = "Invoice No,Date,Item,Qty,Amount,Profit,Discount\n1,2026-01-05,Rice,2,\"1,200\",100,10\n2,bad,Rice,1,5,1,0\n3,2026-02-05,Dal,1,50,5,0\n"
    df, q = data.load_sales(io.StringIO(csv))
    assert q.invalid_rows == 1 and df["sales"].iloc[0] == 1200 and df["discount"].iloc[0] == 0.1
    with pytest.raises(data.DataError):
        data.load_sales(io.StringIO("a,b\n1,2\n"))


def test_profit_change_is_exact(df):
    for m in an.monthly(df).index[1:]:
        c = an.explain_change(df, m)
        assert c["sales_effect"] + c["margin_effect"] == pytest.approx(c["change"])
    assert an.latest_decline(df)["month"] == "Oct 2026"


def test_forecast_has_no_leakage_and_picks_lowest_error(df):
    panel = np.arange(24, dtype=float).reshape(2, 12)
    changed = panel.copy()
    changed[:, 8:] = 999
    a, b = fc._backtest(panel, 5), fc._backtest(changed, 5)
    for m in a:  # predictions for months 5..8 may use only months before them
        assert np.allclose(a[m][:, :4], b[m][:, :4])
    f = fc.sales_forecast(df)
    assert f.best == f.scores["MAE"].idxmin() and len(f.future) == 3 and (f.future["low"] <= f.future["forecast"]).all()
    assert fc.sales_forecast(df[df["month"] < "2026-04-01"]) is None


def test_inventory_rules(df):
    s = iv.analyse(df, iv.sample_inventory(), fc.product_demand(df))
    assert s.loc["Monitor", "status"] == "Out of stock" and s.loc["Monitor", "reorder_qty"] > 0
    assert (s.loc[s.status == "Healthy", "reorder_qty"] == 0).all()
    assert (s.loc[s.status == "Overstock", "excess_units"] > 0).all()
    extra = iv.read_inventory(io.StringIO("product,stock_on_hand,lead_time_days\nMystery,5,3\n"))
    assert iv.analyse(df, extra, None).loc["Mystery", "status"] == "No sales history"
    with pytest.raises(data.DataError):
        iv.read_inventory(io.StringIO("product,stock_on_hand,lead_time_days\nDesk,-1,3\n"))


def test_dataset_has_no_customers_and_rfm_uses_only_real_ones(loaded):
    df, q = loaded
    assert q.customer_field is None and cu.rfm(df) is None
    csv = "Order ID,Order Date,Product,Quantity,Sales,Profit,Customer Name\n" + "".join(
        f"{i},{i:02d}-01-2026,Rice,1,100,10,{n}\n" for i, n in enumerate(["Asha", "Asha", "Ravi", "", "walk-in"], 1))
    d, q = data.load_sales(io.StringIO(csv))
    table, stats = cu.rfm(d)
    assert q.customer_field == "Customer Name" and set(table.index) == {"Asha", "Ravi"}
    assert stats["repeat_rate_pct"] == 50 and table.loc["Asha", "monetary"] == 200
    assert not list(data.DATA_DIR.rglob("*customer*"))


def test_inventory_keeps_track_of_whose_value_it_is(df):
    before = iv.for_editing(iv.sample_inventory(), df["product"].unique())
    assert (before[["stock_source", "lead_source"]] == iv.SAMPLE).all().all()
    after = before.copy()
    row = before["product"].eq
    after.loc[row("Desk"), "stock_on_hand"] = 12
    after.loc[row("Laptop"), "lead_time_days"] = 3
    after.loc[row("Printer"), "reorder_threshold"] = 9
    out = iv.apply_edits(before, after, row("Stapler")).set_index("product")
    assert list(out.loc["Desk", ["stock_source", "lead_source"]]) == [iv.OWN, iv.SAMPLE]
    assert list(out.loc["Laptop", ["stock_source", "lead_source"]]) == [iv.SAMPLE, iv.OWN]
    assert list(out.loc["Stapler", ["stock_source", "lead_source"]]) == [iv.OWN, iv.OWN]
    assert (out.loc["Printer", ["stock_source", "lead_source"]] == iv.SAMPLE).all()
    again = iv.read_inventory(io.StringIO(out.to_csv()))   # survives saving
    assert again.set_index("product")["stock_source"].equals(out["stock_source"])
    a = iv.analyse(df, again, fc.product_demand(df))
    assert a.index[a["is_own"]].tolist() == ["Stapler"]


def test_own_threshold_overrides_calculation(df):
    inv = iv.read_inventory(io.StringIO("product,stock_on_hand,lead_time_days,reorder_threshold\nDesk,20,14,25\nMonitor,20,10,\n"))
    a = iv.analyse(df, inv, fc.product_demand(df))
    assert a.loc["Desk", "reorder_point"] == 25 and a.loc["Desk", "status"] == "Low stock" and a.loc["Desk", "reorder_qty"] == 5
    assert a.loc["Monitor", "reorder_point"] == a.loc["Monitor", "calculated_reorder_point"]


def test_demo_shops_carry_no_ratings_prices_or_reviews():
    d = mk.load_demo(18.52, 73.85, 3000)
    assert len(d) and d[["rating", "review_count", "price_index", "review_text", "opening_hours", "website", "delivery"]].isna().all().all()
    assert d["name"].str.startswith("Demo").all()


def test_market_parsing_and_demo(df):
    payload = {"elements": [{"lat": 18.521, "lon": 73.85, "tags": {"shop": "convenience", "name": "A"}},
                            {"center": {"lat": 18.53, "lon": 73.85}, "tags": {"shop": "stationery"}},
                            {"lat": 1, "lon": 1, "tags": {"shop": "tattoo"}}]}
    c = mk.parse_overpass(payload, 18.52, 73.85)
    assert list(c["offering"]) == ["Grocery & general", "Stationery"] and c["distance_m"].iloc[0] == pytest.approx(111, abs=2)
    empty = mk.parse_overpass({"elements": []}, 18.52, 73.85)
    assert mk.competition(empty, 1000)["direct_competitors"] == 0
    assert len(mk.opportunities(empty, an.breakdown(df, "category"))) == len(mk.OFFERINGS)
    assert (mk.load_demo(18.52, 73.85, 500)["distance_m"] <= 500).all()


def test_sample_values_never_reach_the_advisor(sample_facts):
    f = sample_facts
    text = json.dumps(f, allow_nan=False)
    assert f["inventory"]["restock"] == [] and f["inventory"]["overstock"] == [] and f["local_market"]["available"] is False
    assert "Demo " not in text and "stock_on_hand" not in text
    assert {a["title"] for a in f["recommended_actions"]} == {"Cap routine discounts at 10%", "Set a minimum margin for bulk orders", "Enter your real stock levels"}
    assert "no real stock levels" in advisor.ask_rules("Which products should I restock?", f)
    assert "no real competitor data" in advisor.ask_rules("How competitive is my business location?", f)
    assert "no real competitor data" in advisor.ask_rules("What opportunities exist in my local market?", f)


def test_advisor_uses_only_owner_rows(all_facts):
    assert [r["product"] for r in all_facts["inventory"]["restock"]] == ["Desk"]
    assert [r["product"] for r in all_facts["inventory"]["overstock"]] == ["Notebook"]
    text = advisor.ask_rules("Which products should I restock?", all_facts)
    assert "Desk" in text and "Monitor" not in text and "10 products are left out" in text


def test_advisor_answers_are_grounded(all_facts, sample_facts):
    expect = dict(zip(advisor.SUGGESTED, ["profit", "restock", "best", "location", "market", "actions"]))
    for q, name in expect.items():
        assert advisor.intent(q) == name
    for f in (all_facts, sample_facts):
        json.dumps(f, allow_nan=False)
        for q in advisor.SUGGESTED + ["forecast", "discounts", "customers", "overstock", "worst products", "hello"]:
            answer = advisor.ask_rules(q, f)
            assert len(answer) > 60
            # the only derived figures are totals of listed items
            allowed = {f"{sum(r['reorder_cost'] for r in f['inventory']['restock']):,.0f}"}
            assert set(advisor.unmatched_figures(answer, f)) <= allowed, (q, answer)
    text = advisor.ask_rules("Why has my profit decreased?", all_facts)
    assert "did not fall" in text and "Oct 2026" in text


def test_figure_check_flags_unknown_numbers(all_facts):
    assert advisor.unmatched_figures("Sales were ₹287,434.50, margin 16.7%.", all_facts) == []
    assert advisor.unmatched_figures("Your rent is ₹98,765.", all_facts) == ["98,765"]


def test_months_in_progress_are_not_compared(loaded):
    df, _ = loaded
    partial = df[df["date"] <= "2026-12-08"]
    assert an.complete_months(partial)["month"].max() == pd.Timestamp("2026-11-01")
    assert an.complete_months(df)["month"].max() == pd.Timestamp("2026-12-01")


def test_claude_request_shape(all_facts):
    """Checks the request we send. The fake server exists only in this test, never in the app."""
    import anthropic
    try:
        import httpx2 as httpx  # SDK 2.x
    except ImportError:
        import httpx
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content), beta=req.headers["anthropic-beta"])
        return httpx.Response(200, json={"id": "m", "type": "message", "role": "assistant", "model": "served-model", "stop_reason": "end_turn",
                                         "stop_sequence": None, "content": [{"type": "text", "text": "ok"}],
                                         "usage": {"input_tokens": 1, "output_tokens": 1}})
    client = anthropic.Anthropic(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    hist = [{"role": "assistant", "content": "hi"}, {"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
    assert advisor.ask_claude("q", all_facts, hist, "k", client) == ("ok", "served-model")
    assert seen["messages"][0]["role"] == "user" and seen["fallbacks"] == "default" and "FACTS" in seen["system"][0]["text"]


def test_live_lookup_retries_a_busy_server_then_gives_up(monkeypatch):
    calls = []

    class Reply:
        def __init__(self, ok):
            self.ok = ok

        def raise_for_status(self):
            if not self.ok:
                raise mk.requests.HTTPError("504")

        def json(self):
            return SHOPS
    monkeypatch.setattr(mk.requests, "post", lambda url, **k: calls.append(url) or Reply(len(calls) == 4))
    assert len(mk.fetch_live(18.52, 73.85, 1500, pause=0)) == 6 and calls == mk.OVERPASS * 2
    monkeypatch.setattr(mk.requests, "post", lambda url, **k: Reply(False))
    with pytest.raises(mk.LiveDataError):
        mk.fetch_live(18.52, 73.85, 1500, pause=0)
