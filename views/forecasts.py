import plotly.graph_objects as go
import streamlit as st

from vyapariq import state, ui
from vyapariq.state import money

df, q = state.sales()
sym = state.profile()["currency"]
ui.page("Forecasts", "Five methods are tested on past months they had not seen. The most accurate one makes the forecast.")
c1, c2, c3 = st.columns([1, 1, 2], vertical_alignment="bottom")
what = c1.segmented_control("Forecast", ["Sales", "Profit"], default="Sales") or "Sales"
horizon = c2.slider("Months ahead", 1, 6, 3)
excl = c3.toggle("Leave out one-off bulk orders", True, help="Recommended. A single huge order would distort the typical month.")
fs, fp = state.forecasts(df, excl, horizon)
f = fs if what == "Sales" else fp
if f is None:
    st.info("At least 8 full months of sales are needed for a forecast.")
    st.stop()

nxt, s = f.future.iloc[0], f.scores.loc[f.best]
ui.kpi_row([(f"{what} in {f.future.index[0]:%b %Y}", money(nxt.forecast), f"likely {money(nxt.low)} to {money(nxt.high)}", ""),
            ("Method used", f.best, "lowest error in testing", ""),
            ("Typical error", f"{s['WAPE %']:.0f}%", f"about {money(s['MAE'])} a month", "")])
with st.container(border=True, key="card_17"):
    st.subheader(f"{what}: history and forecast")
    h, u = f.history, f.future
    x = [h.index[-1], *u.index]
    fig = go.Figure()
    fig.add_scatter(x=x, y=[h.iloc[-1], *u.high], mode="lines", line=dict(width=0), hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=x, y=[h.iloc[-1], *u.low], mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(244,114,48,.16)", name="Likely range (about 80%)", hoverinfo="skip")
    fig.add_scatter(x=h.index, y=h, name="Actual", mode="lines+markers", line=dict(color=ui.BLUE, width=2), marker_size=8, hovertemplate=sym + "%{y:,.0f}")
    fig.add_scatter(x=x, y=[h.iloc[-1], *u.forecast], name="Forecast", mode="lines+markers", line=dict(color=ui.ORANGE, width=2, dash="dash"),
                    marker=dict(size=[0] + [8] * len(u)), hovertemplate=sym + "%{y:,.0f}")
    ui.style(fig, 360, money=sym, legend=True).update_layout(hovermode="x unified").update_xaxes(tickformat="%b %y")
    ui.chart(fig.update_yaxes(rangemode="tozero"), "fc")
if not f.beats_average:
    st.info(f"Machine learning did not beat simple methods here, so the forecast uses “{f.best.lower()}”. With only {len(f.history)} months "
            "of data and no steady trend, treat it as a planning range, not a promise.", icon=":material/info:")

a, b = st.columns(2)
with a.container(border=True, key="card_18"):
    st.subheader("How the methods compared")
    st.dataframe(f.scores.reset_index(), hide_index=True, width="stretch", column_config={
        "MAE": st.column_config.NumberColumn("Average error", format="%.0f"), "RMSE": st.column_config.NumberColumn("RMSE", format="%.0f"),
        "WAPE %": st.column_config.NumberColumn("Error % (WAPE)", format="%.1f%%")})
    st.caption(f"Tested on {len(f.backtest)} months, each predicted using only earlier months. Lower is better.")
with b.container(border=True, key="card_19"):
    st.subheader("Prediction against actual")
    fig = go.Figure()
    fig.add_scatter(x=f.backtest.index, y=f.backtest["Actual"], name="Actual", mode="lines+markers", line=dict(color=ui.BLUE, width=2), marker_size=8, hovertemplate=sym + "%{y:,.0f}")
    fig.add_scatter(x=f.backtest.index, y=f.backtest[f.best], name=f.best, mode="lines+markers", line=dict(color=ui.ORANGE, width=2, dash="dash"), marker_size=8, hovertemplate=sym + "%{y:,.0f}")
    ui.style(fig, 240, money=sym, legend=True).update_layout(hovermode="x unified").update_xaxes(tickformat="%b")
    ui.chart(fig.update_yaxes(rangemode="tozero"), "bt")

st.header("Product demand")
d = state.demand(df)
tot = d.future.sum(axis=1).sort_values(ascending=False)
a, b = st.columns([3, 2])
with a.container(border=True, key="card_20"):
    st.subheader("Expected units, next three months")
    ui.chart(ui.hbar(tot.index[:15], tot.values[:15], "{:.0f}"), "dem")
with b.container(border=True, key="card_21"):
    st.subheader("One product in detail")
    pick = st.selectbox("Product", tot.index)
    fig = go.Figure()
    fig.add_bar(x=d.history.columns, y=d.history.loc[pick], name="Sold", marker=dict(color=ui.BLUE, cornerradius=4), hovertemplate="%{x|%b %Y}: %{y:.0f}<extra>Sold</extra>")
    fig.add_bar(x=d.future.columns, y=d.future.loc[pick], name="Forecast", marker=dict(color=ui.ORANGE, cornerradius=4), hovertemplate="%{x|%b %Y}: %{y:.1f}<extra>Forecast</extra>")
    ui.chart(ui.style(fig, 270, legend=True).update_xaxes(tickformat="%b %y"), "one")
    st.caption("Bulk orders are always left out of product demand.")
base = d.scores.loc["Average so far", "WAPE %"]
st.info(f"Product demand uses “{d.best.lower()}”, trained on all products together. Its typical error is {d.scores.loc[d.best, 'WAPE %']:.0f}%, "
        f"against {base:.0f}% for a plain average.", icon=":material/info:")
if state.is_bundled():
    st.caption("In this dataset every product sells only in alternate months. That pattern helps the model score well, but real shops rarely behave this way.")
