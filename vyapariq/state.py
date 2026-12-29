"""Session state, the saved profile, and one cached bundle of results shared by every page."""
from __future__ import annotations

import io
import json
from datetime import datetime

import requests
import streamlit as st

from . import analytics as an, customers as cu, facts, forecast as fc, inventory as iv, market as mk
from .data import BUNDLED_SALES, ROOT, load_sales

PROFILE = ROOT / "user_data" / "profile.json"
KEYS = {"name": str, "industry": str, "place": str, "lat": (int, float), "lon": (int, float), "radius": int, "currency": str}


def load_profile() -> dict | None:
    try:
        p = json.loads(PROFILE.read_text(encoding="utf-8"))
        return p if isinstance(p, dict) and all(isinstance(p.get(k), t) for k, t in KEYS.items()) else None
    except (OSError, ValueError):
        return None


def save_profile(p: dict):
    st.session_state["profile"] = p
    try:
        PROFILE.parent.mkdir(exist_ok=True)
        PROFILE.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass  # read-only folder: the profile still works for this session


def profile() -> dict | None:
    if "profile" not in st.session_state:
        st.session_state["profile"] = load_profile()
    return st.session_state["profile"]


def saved_file(name: str) -> bytes | None:
    """An uploaded file, kept in user_data/ so a page refresh doesn't lose it."""
    slot = f"file_{name}"
    if slot not in st.session_state:
        path = PROFILE.parent / f"{name}.csv"
        st.session_state[slot] = path.read_bytes() if path.is_file() else None
    return st.session_state[slot]


def save_file(name: str, blob: bytes | None) -> bool:
    """Returns False if the file could only be kept for this session."""
    st.session_state[f"file_{name}"] = blob
    path = PROFILE.parent / f"{name}.csv"
    try:
        if blob is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(blob)
    except OSError:
        return False
    return True


def money(x, decimals=0) -> str:
    return f"{'-' if x < 0 else ''}{profile()['currency']}{abs(x):,.{decimals}f}"


@st.cache_data(show_spinner=False)
def _sales(blob: bytes | None):
    return load_sales(io.BytesIO(blob) if blob else BUNDLED_SALES)


def sales():
    return _sales(saved_file("sales"))


@st.cache_data(show_spinner="Testing forecasting models…")
def forecasts(df, exclude_bulk: bool = True, horizon: int = 3):
    return fc.sales_forecast(df, "sales", horizon, exclude_bulk), fc.sales_forecast(df, "profit", horizon, exclude_bulk)


@st.cache_data(show_spinner="Testing demand models…")
def demand(df):
    return fc.product_demand(df)


def is_bundled() -> bool:
    return saved_file("sales") is None


def inventory():
    """The owner's saved stock table, else sample values (bundled dataset only), else None."""
    own = saved_file("inventory")
    if own is None:
        return iv.sample_inventory() if is_bundled() else None
    if b"stock_source" not in own.split(b"\n", 1)[0] and is_bundled():
        # Saved by an earlier version, without sources: anything equal to a sample value stays a sample.
        inv = iv.read_inventory(io.BytesIO(own))
        ref = iv.sample_inventory().set_index("product").reindex(inv["product"]).reset_index()
        inv["stock_source"] = inv["stock_source"].mask(inv["stock_on_hand"] == ref["stock_on_hand"], iv.SAMPLE)
        inv["lead_source"] = inv["lead_source"].mask(inv["lead_time_days"] == ref["lead_time_days"], iv.SAMPLE)
        return inv
    return iv.read_inventory(io.BytesIO(own))


def save_inventory(inv) -> bool:
    return save_file("inventory", inv.to_csv(index=False).encode())


def stock():
    inv = inventory()
    df, _ = sales()
    return None if inv is None else iv.analyse(df, inv, demand(df), profile().get("service_level", "95%"))


def _saved_market_path():
    return PROFILE.parent / "osm_last_result.json"


def _save_market(c, lat, lon, radius):
    try:
        PROFILE.parent.mkdir(exist_ok=True)
        _saved_market_path().write_text(json.dumps({"lat": lat, "lon": lon, "radius": radius, "saved_at": f"{datetime.now():%d %b %Y, %H:%M}",
                                                    "shops": json.loads(c.to_json(orient="records"))}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _saved_market(lat, lon, radius):
    """The last real OpenStreetMap result for exactly this place, or None."""
    try:
        d = json.loads(_saved_market_path().read_text(encoding="utf-8"))
        if (d["lat"], d["lon"], d["radius"]) == (lat, lon, radius):
            return mk.from_saved(d["shops"], lat, lon), d["saved_at"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


@st.cache_data(ttl=3600, show_spinner="Looking up nearby shops on OpenStreetMap…")
def live_shops(lat: float, lon: float, radius: int):
    c = mk.fetch_live(lat, lon, radius)
    _save_market(c, lat, lon, radius)  # inside the cache, so the saved time is the fetch time
    return c


@st.cache_data(ttl=120, show_spinner=False)
def street_map_online() -> bool:
    """Can the map library and map images be loaded? The app and browser share one computer."""
    try:
        return all(requests.get(u, headers=mk.HEADERS, timeout=4).ok for u in
                   ("https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css", "https://tile.openstreetmap.org/0/0/0.png"))
    except requests.RequestException:
        return False


def market() -> dict:
    """Competitors here. If live data fails: the last real result for this place, else nothing. Never fictional shops."""
    p = profile()
    place = lat, lon, radius = p["lat"], p["lon"], p["radius"]
    mode = st.session_state.get("market_mode", "live")
    source, c, error, saved_at = "none", None, None, None
    if mode == "demo":
        source, c = "demo", mk.load_demo(*place)
    elif mode == "upload":
        if saved_file("market"):
            source, c = "upload", mk.load_upload(io.BytesIO(saved_file("market")), *place)
    else:
        if st.session_state.get("live_failed") != place:  # after a failure, wait for "Try again"
            try:
                source, c = "live", live_shops(*place)
            except mk.LiveDataError:
                st.session_state["live_failed"] = place
        if c is None:
            error = "Live shop data from OpenStreetMap could not be loaded."
            if saved := _saved_market(*place):
                source, (c, saved_at) = "saved", saved
    out = {"source": source, "source_label": mk.SOURCES[source] + (f", {saved_at}" if saved_at else ""), "is_real": source in ("live", "saved", "upload"),
           "saved_at": saved_at, "error": error, "shops": c}
    if c is not None:
        df, _ = sales()
        out |= {"competition": mk.competition(c, radius), "opportunities": mk.opportunities(c, an.breakdown(df, "category")), "themes": mk.review_themes(c)}
    return out


def all_facts() -> dict:
    df, q = sales()
    s, p = forecasts(df)
    r = cu.rfm(df)
    return facts.build(profile(), df, q, s, p, demand(df), stock(), cu.segment_profile(df), r[1] if r else None, market())
