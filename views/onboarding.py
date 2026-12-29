import io

import streamlit as st

from vyapariq import market as mk, state, ui
from vyapariq.data import ROOT, DataError, load_sales

INDUSTRIES = [("🛒", "Retail: grocery / general store", "Full analytics", True), ("🍽️", "Restaurants", "Preview, coming later", False),
              ("👗", "Fashion", "Preview, coming later", False), ("🏭", "Manufacturing", "Preview, coming later", False)]
p = state.profile()
first = p is None
if first:
    st.image(ROOT / "assets" / "logo_dark.svg", width=190)
ui.page("Set up your business" if first else "Business setup",
        "See how your shop is doing, what is likely to sell, and what the market around you is missing.")

st.subheader("1. What do you run?")
for col, (icon, name, note, live) in zip(st.columns(4), INDUSTRIES):
    col.html(f'<div class="ind {"on" if live else ""}"><div class="i">{icon}</div><b>{name}</b><span>{"✓ Selected. " if live else ""}{note}</span></div>')

st.subheader("2. Business details")
a, b = st.columns([3, 1])
name = a.text_input("Business name", value=p["name"] if p else "", placeholder="e.g. Sharma General Store", max_chars=60)
symbols = ["₹", "$", "€", "£"]
currency = b.selectbox("Currency symbol", symbols, index=symbols.index(p["currency"]) if p and p["currency"] in symbols else 0,
                       help="Only a label. The sales file doesn't state a currency, and amounts are not converted.")

st.subheader("3. Where is it?")
modes = ["Choose a city", "Search an address", "Enter coordinates"]
how = st.radio("Location method", modes, index=0 if first else 2, horizontal=True, label_visibility="collapsed")
place, lat, lon = None, None, None
if how == modes[0]:
    city = st.selectbox("City", list(mk.CITIES), index=None, placeholder="Select a city")
    if city:
        place, (lat, lon) = f"{city} (city centre)", mk.CITIES[city]
        st.caption("This uses the city centre. For your real street, search an address or enter coordinates.")
elif how == modes[1]:
    with st.form("search", border=False):
        q = st.text_input("Address, area or landmark", placeholder="e.g. Kothrud, Pune")
        if st.form_submit_button("Search") and q.strip():
            try:
                st.session_state["places"] = mk.geocode(q.strip())
                if not st.session_state["places"]:
                    st.warning("No match found. Try a nearby landmark, or enter coordinates.")
            except mk.LiveDataError as e:
                st.session_state["places"] = []
                st.warning(f"{e} Choose a city or enter coordinates instead.")
    found = st.session_state.get("places") or []
    if found:
        hit = found[st.selectbox("Matches", range(len(found)), format_func=lambda i: found[i]["name"])]
        place, lat, lon = hit["name"][:80], hit["lat"], hit["lon"]
else:
    c1, c2, c3 = st.columns([2, 1, 1])
    place = c1.text_input("Area name", value=p["place"] if p else "", max_chars=80) or "My location"
    lat = c2.number_input("Latitude", -85.0, 85.0, p["lat"] if p else 18.5204, format="%.5f")
    lon = c3.number_input("Longitude", -180.0, 180.0, p["lon"] if p else 73.8567, format="%.5f")
radius = st.slider("Market radius (metres)", 500, 3000, p["radius"] if p else 1500, 250)

st.subheader("4. Sales data")
src = st.radio("Sales data", ["Use the included Kaggle dataset", "Upload my own CSV"], index=0 if state.is_bundled() else 1,
               horizontal=True, label_visibility="collapsed")
blob, data_ok = None, True
if src.startswith("Use"):
    st.caption("120 orders from 2026. Its products are technology, furniture and office supplies, not groceries.")
else:
    up = st.file_uploader("Sales CSV", type="csv", help="Needs Order ID, Order Date, Product, Quantity, Sales and Profit. "
                          "Category, Region, Discount, Customer Segment and Customer ID are optional.")
    blob = up.getvalue() if up else state.saved_file("sales")
    data_ok = blob is not None
    if blob:
        try:
            _, rep = load_sales(io.BytesIO(blob))
            st.success(f"{rep.clean_rows} usable rows found.")
        except DataError as e:
            data_ok = False
            st.error(str(e))

ready = bool(name.strip()) and lat is not None and data_ok
if st.button("Open my dashboard" if first else "Save changes", type="primary", disabled=not ready):
    if blob != state.saved_file("sales"):
        state.save_file("sales", blob)
        state.save_file("inventory", None)  # stock belongs to the old product list
        st.session_state.pop("chat", None)
    st.session_state.pop("live_failed", None)
    state.save_profile({**(p or {}), "name": name.strip(), "industry": "Retail: grocery / general store", "place": place, "lat": float(lat),
                        "lon": float(lon), "radius": int(radius), "currency": currency})
    if first:
        st.session_state["setup_done"] = True
        st.rerun()
    st.toast("Saved")
if not ready:
    st.caption("Add a business name, a location and sales data to continue.")
