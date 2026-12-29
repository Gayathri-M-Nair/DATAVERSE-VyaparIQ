"""Open every page in a simulated browser session, with the bundled file and with a bare-minimum upload."""
import csv
import json
from collections import defaultdict

import pytest
from streamlit.testing.v1 import AppTest

from vyapariq import advisor, inventory as iv, market, state
from vyapariq.data import BUNDLED_SALES

PAGES = {"dashboard": "Dashboard", "forecasts": "Forecasts", "stock": "Inventory", "customer_insights": "Customers", "local_market": "Local market",
         "ai_advisor": "Business advisor", "data_quality": "Data and quality", "onboarding": "Business setup"}
PROFILE = {"name": "Shop <b>x</b>", "industry": "Retail", "place": "Pune", "lat": 18.52, "lon": 73.85, "radius": 1500, "currency": "₹"}
SMALL = b"Order ID,Order Date,Product,Quantity,Sales,Profit\n1,05-01-2026,Rice,2,200,20\n2,07-02-2026,Dal,1,90,12\n"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "PROFILE", tmp_path / "profile.json")

    def offline(*a, **k):
        raise market.LiveDataError("OpenStreetMap could not be reached.")
    monkeypatch.setattr(state, "live_shops", offline)
    monkeypatch.setattr(state, "street_map_online", lambda: False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def open_page(page, blob=None, **session):
    at = AppTest.from_file("../app.py", default_timeout=60)
    at.session_state["profile"] = PROFILE
    at.session_state["file_sales"] = blob
    for k, v in session.items():
        at.session_state[k] = v
    at.run()
    at.switch_page(f"views/{page}.py").run()
    assert not at.exception, at.exception[0].message
    assert at.title[0].value == PAGES[page]
    return at


def everything(at) -> str:
    return " ".join(str(getattr(e, "value", "")) for kind in ("markdown", "caption", "warning", "info", "success", "header", "subheader") for e in getattr(at, kind))


def figures(at) -> list[dict]:
    return [json.loads(e.proto.spec) for e in at.get("plotly_chart")]


def values(v):
    """Plotly may pack numbers as base64."""
    if isinstance(v, dict):
        import base64

        import numpy as np
        return np.frombuffer(base64.b64decode(v["bdata"]), dtype=v["dtype"]).tolist()
    return v


@pytest.mark.parametrize("blob", [None, SMALL], ids=["bundled", "minimal"])
@pytest.mark.parametrize("page", PAGES)
def test_page_opens(page, blob):
    open_page(page, blob)


def test_dashboard_charts_match_the_raw_file():
    """Recalculate from the CSV with plain Python, then compare with what is drawn."""
    seen, month_s, month_p, prod, cat, reg = set(), defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
    with open(BUNDLED_SALES, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if tuple(r.values()) in seen:
                continue
            seen.add(tuple(r.values()))
            m, p = int(r["Order Date"][3:5]), float(r["Profit"])
            month_s[m] += float(r["Sales"])
            month_p[m] += p
            prod[r["Product"]] += p
            cat[r["Category"]] += p
            reg[r["Region"]] += p
    figs = [f["data"][0] for f in figures(open_page("dashboard"))]
    assert values(figs[0]["y"]) == pytest.approx([month_s[m] for m in range(1, 13)])
    assert values(figs[1]["y"]) == pytest.approx([month_p[m] for m in range(1, 13)])
    for fig, truth in zip(figs[2:5], (prod, cat, reg)):
        assert dict(zip(fig["y"], values(fig["x"]))) == pytest.approx(truth)
    assert values(figs[5]["y"]) == pytest.approx([month_p[11], (month_s[12] - month_s[11]) * month_p[11] / month_s[11],
                                                  month_p[12] - month_s[12] * month_p[11] / month_s[11], month_p[12]])


def test_customers_page_explains_the_limit():
    text = everything(open_page("customer_insights"))
    assert "doesn't say who bought what" in text and "Customer Segment" in text and "DEMO-" not in text


def test_no_shops_are_invented_when_live_data_fails():
    at = open_page("local_market")
    assert "could not be loaded" in everything(at) and "Demo " not in str([d.value for d in at.dataframe])
    assert not at.dataframe


def test_last_real_result_is_reused_when_offline():
    shops = [{"name": "Real Kirana", "offering": market.CORE, "shop_type": "convenience", "lat": 18.521, "lon": 73.85}]
    state.PROFILE.with_name("osm_last_result.json").write_text(json.dumps({"lat": 18.52, "lon": 73.85, "radius": 1500, "saved_at": "1 Jan", "shops": shops}))
    at = open_page("local_market")
    assert "saved 1 Jan" in everything(at) and "Real Kirana" in str(at.dataframe[0].value)


def test_demo_shops_are_labelled_and_kept_from_the_advisor():
    at = open_page("local_market", market_mode="demo")
    assert "fictional" in everything(at) and any("example only" in h.value for h in at.header)
    assert "no real competitor data" in ask(open_page("ai_advisor", market_mode="demo"), "How competitive is my business location?")


def ask(at, question):
    at.chat_input[0].set_value(question).run()
    assert not at.exception
    return at.session_state["chat"][-1]["content"]


def test_answers_say_whether_ai_wrote_them(monkeypatch):
    at = open_page("ai_advisor")
    assert "Rule-based mode" in everything(at)
    ask(at, "What are my best-performing products?")
    assert at.session_state["chat"][-1]["kind"] == "rules" and "Rule-based answer" in everything(at)

    def down(*a, **k):
        raise advisor.AdvisorError("The AI service could not be reached.")
    monkeypatch.setattr(advisor, "ask_claude", down)
    at = open_page("ai_advisor", api_key="k")
    ask(at, "What are my best-performing products?")
    last = at.session_state["chat"][-1]
    assert last["kind"] == "rules" and "Claude was not used" in last["note"] and "AI answer from Claude" not in everything(at)


def test_stock_settings_survive_a_new_session():
    inv = iv.sample_inventory()
    edited = inv.copy()
    edited.loc[edited["product"] == "Desk", ["stock_on_hand", "lead_time_days", "reorder_threshold"]] = [50, 21, 8]
    state.PROFILE.parent.joinpath("inventory.csv").write_bytes(iv.apply_edits(inv, edited, edited["product"] == "").to_csv(index=False).encode())
    at = open_page("stock")   # a fresh session reads the saved file
    shown = at.dataframe[-1].value.set_index("product")
    assert list(shown.loc["Desk", ["source", "stock_on_hand", "lead_time_days", "reorder_point", "rule"]]) == ["Yours", 50, 21, 8, "Your threshold"]
    assert shown["source"].drop("Desk").eq("Sample").all() and "11 of 12 products use sample values" in everything(at)


def test_live_result_with_no_reviews_opens_every_market_view(monkeypatch):
    """OpenStreetMap never has reviews or ratings; the page must still work."""
    payload = {"elements": [{"type": "node", "id": i, "lat": 18.52 + i / 2000, "lon": 73.85, "tags": {"shop": "convenience", "name": f"<b>Shop {i}</b>"}} for i in range(1, 8)]}
    monkeypatch.setattr(state, "live_shops", lambda *place: market.parse_overpass(payload, place[0], place[1]))
    at = open_page("local_market")
    assert "7 real shops found" in everything(at) and "openstreetmap.org/node/1" in at.dataframe[0].value["osm_url"].iloc[0]
    assert "7 grocery or general stores" in ask(open_page("ai_advisor"), "How competitive is my business location?")
