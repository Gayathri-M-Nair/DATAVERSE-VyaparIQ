import html
import io

import folium
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

from vyapariq import market as mk, state, ui
from vyapariq.data import DataError
from vyapariq.state import money

p = state.profile()
ui.page("Local market", f"Shops within {p['radius'] / 1000:g} km of {p['place']}, matched against what you sell.")
MODES = {"live": "Live map data", "demo": "Demonstration data", "upload": "My own observations"}
mode = st.segmented_control("Competitor source", list(MODES), format_func=MODES.get, default=st.session_state.get("market_mode", "live"), required=True)
st.session_state["market_mode"] = mode
if mode == "upload":
    st.caption("Record what you can see publicly: shop names, ratings, price levels. "
               "Columns: name, offering, lat, lon. Optional: rating, review_count, price_index (100 = same as yours), review_text, opening_hours, website, delivery.")
    st.caption("Offerings: " + ", ".join(mk.OFFERINGS))
    up = st.file_uploader("Competitor CSV", type="csv")
    if up:
        try:
            mk.load_upload(io.BytesIO(up.getvalue()), p["lat"], p["lon"], p["radius"])
            state.save_file("market", up.getvalue())
        except DataError as e:
            st.error(str(e))
    if not state.saved_file("market"):
        st.info("Upload a file to see your own observations.")
        st.stop()

m = state.market()
if m["error"]:
    a, b = st.columns([5, 1], vertical_alignment="center")
    a.warning(m["error"] + (f" Showing the last real result for this location, saved {m['saved_at']}." if m["source"] == "saved" else
                            " No real result has been saved for this location yet, so no shops are shown."), icon=":material/cloud_off:")
    if b.button("Try again", width="stretch"):
        st.session_state.pop("live_failed", None)
        st.rerun()
demo = m["source"] == "demo"
if demo:
    st.warning("**Demonstration data: these shops are fictional.** They only show how this page works. The advisor ignores them.", icon=":material/science:")
elif m["source"] == "live":
    st.success(f"Live from OpenStreetMap: {len(m['shops'])} real shops found. Volunteers build this map, so small shops are often missing.", icon=":material/public:")

c = m["shops"] if m["shops"] is not None else pd.DataFrame(columns=mk.COLUMNS + ["distance_m"])
if m["shops"] is not None:
    comp = m["competition"]
    ui.kpi_row([("Mapped competition" + (" (example)" if demo else ""), "Unclear" if comp["low_coverage"] else comp["level"], f"{comp['density_per_km2']} grocery stores per km²", ""),
                ("Direct competitors", comp["direct_competitors"], "grocery and general stores", ""),
                ("Nearest", f"{comp['nearest_m']} m" if comp["nearest_name"] else "None found", comp["nearest_name"] or "in this radius", ""),
                ("All relevant shops", comp["all_shops"], "across six offerings", "")])
    if comp["low_coverage"] and not demo:
        st.warning("Very few shops are recorded here. The map is probably incomplete, so check on foot before trusting any gap below.", icon=":material/warning:")

a, b = st.columns([3, 2])
with a.container(border=True, key="card_12"):
    st.subheader("Map")
    group = {mk.CORE: ("Direct competitors", ui.BLUE), "Fresh produce": ("Other food", ui.AQUA), "Bakery & dairy": ("Other food", ui.AQUA)}
    fmap = folium.Map([p["lat"], p["lon"]], zoom_start=14 if p["radius"] > 1200 else 15)
    # Only Leaflet is needed; Folium's jQuery, Bootstrap and icon fonts would add more sites that can fail.
    fmap.default_js = [x for x in fmap.default_js if x[0] == "leaflet"]
    fmap.default_css = [x for x in fmap.default_css if x[0] == "leaflet_css"]
    folium.Circle([p["lat"], p["lon"]], radius=p["radius"], color="#0f5c4d", weight=1, fill=True, fill_opacity=.05).add_to(fmap)
    for r in c.itertuples():
        # Names come from public data: escape them before they reach the map's HTML.
        text = f"<b>{html.escape(str(r.name))}</b><br>{html.escape(str(r.shop_type))}, {r.distance_m:.0f} m"
        folium.CircleMarker([r.lat, r.lon], radius=7, color="#fff", weight=2, fill=True, fill_opacity=.95,
                            fill_color=group.get(r.offering, ("", ui.ORANGE))[1], tooltip=folium.Tooltip(text)).add_to(fmap)
    folium.CircleMarker([p["lat"], p["lon"]], radius=10, color="#17211e", weight=4, fill=True, fill_color="#fff", fill_opacity=1,
                        tooltip=folium.Tooltip(f"<b>{html.escape(p['name'])}</b> (you)")).add_to(fmap)
    online = state.street_map_online()
    if online:
        t1, t2 = st.tabs(["Street map", "Distance plan"])
        with t1:
            st_folium(fmap, height=430, use_container_width=True, returned_objects=[], key="map")
    else:
        st.info("The street map can't be loaded right now, so this plan shows distance and direction instead.", icon=":material/cloud_off:")
        t2 = st.container()
    with t2:
        north = (c["lat"].astype(float) - p["lat"]) * 111320
        east = (c["lon"].astype(float) - p["lon"]) * 111320 * np.cos(np.radians(p["lat"]))
        fig = go.Figure(go.Scatter(x=east, y=north, mode="markers", text=[html.escape(str(x)) for x in c["name"]], customdata=c["distance_m"],
                                   marker=dict(size=13, color=[group.get(x, ("", ui.ORANGE))[1] for x in c["offering"]], line=dict(color="#fff", width=2)),
                                   hovertemplate="%{text}<br>%{customdata:.0f} m away<extra></extra>"))
        fig.add_scatter(x=[0], y=[0], mode="markers+text", text=["You"], textposition="top center", marker=dict(size=15, symbol="diamond", color="#17211e"), hoverinfo="skip")
        for ring in (p["radius"] / 2, p["radius"]):
            fig.add_shape(type="circle", x0=-ring, x1=ring, y0=-ring, y1=ring, line=dict(color="#cfd8d5", width=1))
            fig.add_annotation(x=0, y=-ring, text=f"{ring:.0f} m", showarrow=False, bgcolor="#fff", font_size=12)
        ui.style(fig, 430).update_xaxes(visible=False).update_yaxes(visible=False, scaleanchor="x")
        ui.chart(fig, "plan")
    st.html('<div style="font-size:.85rem;color:#44524e">' + " &nbsp; ".join(
        f'<span style="color:{col}">●</span> {n}' for n, col in (("Direct competitors", ui.BLUE), ("Other food", ui.AQUA), ("Stationery, electronics, furniture", ui.ORANGE))) + "</div>")
with b.container(border=True, key="card_near"):
    st.subheader("Shops nearby, by offering")
    if m["shops"] is None:
        st.write("No shop data yet. You can:")
        st.markdown("- press **Try again** for live data\n- add shops you know under **My own observations**\n- choose **Demonstration data** to see how this page works")
    else:
        o = m["opportunities"].sort_values("nearby", ascending=False)
        ui.chart(ui.hbar(o["offering"], o["nearby"], "{:.0f}", color=ui.GREY if demo else ui.BLUE), "near")
        if not demo:
            st.subheader("What these shops list publicly")
            n = comp["all_shops"]
            st.markdown(f"- Opening hours: {comp['with_opening_hours']} of {n}\n- Website: {comp['with_website']} of {n}\n- Delivery: {comp['with_delivery']} of {n}")
            st.caption("Not listed doesn't mean not offered.")
if m["shops"] is None:
    st.stop()

st.header("Shops found")
st.dataframe(c[["name", "offering", "shop_type", "distance_m", "address", "opening_hours", "lat", "lon", "osm_url"]].dropna(axis=1, how="all"), hide_index=True, width="stretch",
             column_config={"name": "Name", "offering": "Offering", "shop_type": "Category", "distance_m": st.column_config.NumberColumn("Distance (m)", format="%.0f"),
                            "address": "Address", "opening_hours": "Opening hours", "lat": st.column_config.NumberColumn("Latitude", format="%.5f"),
                            "lon": st.column_config.NumberColumn("Longitude", format="%.5f"), "osm_url": st.column_config.LinkColumn("Map entry", display_text="Open")})

st.header("Opportunities" + (" (example only)" if demo else ""))
st.caption("The score joins two things: how few shops nearby sell it (60%), and your own margin on it (40%)."
           + (" The nearby shops are fictional, so don't act on these." if demo else ""))
for r in m["opportunities"].head(3).itertuples():
    own = (f"You already sell this as {r.own_category}: {r.own_margin_pct:.1f}% margin, {money(r.own_profit)} profit." if r.own_category
           else "You don't sell this yet, so your data can't show demand. Test it small.")
    near = "None mapped nearby." if r.nearby == 0 else f"{r.nearby} nearby; the closest is {r.nearest_m:.0f} m away."
    ui.action_cards([{"area": ("Example, " if demo else "") + f"score {r.score} of 100", "title": r.offering, "detail": f"{near} {own}"}])
with st.expander("All offerings"):
    st.dataframe(m["opportunities"].rename(columns=lambda x: x.replace("_pct", " %").replace("_", " ").capitalize()).round(1), hide_index=True, width="stretch")

rated = c[c["rating"].notna()]
st.header("Prices and reviews")
if rated.empty and m["themes"].empty:
    st.info("**Not available.** OpenStreetMap doesn't hold ratings, prices or reviews, and none are invented here. Add what you see in public listings under “My own observations”.", icon=":material/info:")
else:
    a, b = st.columns(2)
    with a.container(border=True, key="card_14"):
        st.subheader("Ratings you recorded")
        t = rated.sort_values("rating", ascending=False).head(10)
        ui.chart(ui.hbar(t["name"], t["rating"], "{:.1f}"), "rate")
    with b.container(border=True, key="card_15"):
        st.subheader("What reviews mention")
        if len(m["themes"]):
            ui.chart(ui.hbar(m["themes"].index, m["themes"].values, "{:.0f}", color=ui.ORANGE), "themes")
            st.caption("Number of shops whose review text mentions each topic. Mentions can be positive or negative.")
    pr = c[c["price_index"].notna()].sort_values("price_index")
    if len(pr):
        with st.container(border=True, key="card_16"):
            st.subheader("Price levels you recorded (100 = same as yours)")
            ui.chart(ui.hbar(pr["name"], pr["price_index"], "{:.0f}"), "price")
st.caption(f"Source: {m['source_label']}. Map data © OpenStreetMap contributors.")
