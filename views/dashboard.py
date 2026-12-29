import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from vyapariq import analytics as an, state, ui
from vyapariq.state import money

df0, quality = state.sales()
sym = state.profile()["currency"]
ui.page("Dashboard", f"{state.profile()['name']}: sales and profit from {df0['date'].min():%d %b %Y} to {df0['date'].max():%d %b %Y}.")

f1, f2, f3 = st.columns([2, 1, 1])
months = [m for m in an.monthly(df0).index]
if len(months) > 1:
    lo, hi = f1.select_slider("Months", months, (months[0], months[-1]), format_func=lambda m: f"{m:%b %Y}")
else:
    lo = hi = months[0]
cats = f2.multiselect("Category", sorted(df0["category"].unique()), placeholder="All")
regs = f3.multiselect("Region", sorted(df0["region"].unique()), placeholder="All")
df = df0[df0["month"].between(lo, hi)]
if cats:
    df = df[df["category"].isin(cats)]
if regs:
    df = df[df["region"].isin(regs)]
if df.empty:
    st.info("No orders match these filters.")
    st.stop()

k, m = an.kpis(df), an.monthly(df)


# A month in progress would look like a fall, so compare the last two complete months.
complete = an.monthly(an.complete_months(df0)).index.max()
m_cmp = m[m.index <= complete]


def delta(col, points=False):
    s = m_cmp[col]
    if len(s) < 2 or pd.isna(s.iloc[-1]) or pd.isna(s.iloc[-2]) or s.iloc[-2] <= 0:
        return "whole period", ""
    a, b = s.iloc[-2], s.iloc[-1]
    ch = b - a if points else (b / a - 1) * 100
    return f"{abs(ch):.1f}{' pts' if points else '%'} in {s.index[-1]:%b} vs {s.index[-2]:%b}", "up" if ch >= 0 else "down"


ui.kpi_row([("Sales", money(k["revenue"]), *delta("sales")), ("Profit", money(k["profit"]), *delta("profit")),
            ("Profit margin", f"{k['margin_pct']:.1f}%", *delta("margin_pct", True)),
            ("Orders", f"{k['orders']:,}", f"{k['units']:,.0f} units sold", ""), ("Average order", money(k["avg_order"]), "sales per order", "")])

a, b = st.columns(2)
for col, field, title, color in ((a, "sales", "Monthly sales", ui.BLUE), (b, "profit", "Monthly profit", ui.AQUA)):
    with col.container(border=True, key=f"card_{field}"):
        st.subheader(title)
        fig = go.Figure(go.Bar(x=m.index, y=m[field], marker=dict(color=color, cornerradius=4),
                               hovertemplate="%{x|%b %Y}: " + sym + "%{y:,.0f}<extra></extra>"))
        ui.style(fig, 270, money=sym).update_xaxes(tickformat="%b", dtick="M1" if len(m) <= 14 else None)
        ui.chart(fig, f"m_{field}")
bulk = df[df["bulk"]]
if len(bulk):
    r = bulk.nlargest(1, "sales").iloc[0]
    st.info(f"{r['date']:%b %Y} includes one unusually large order: {r['order_id']}, {r['quantity']:.0f} × {r['product']} for {money(r['sales'])} "
            f"at only {r['margin'] * 100:.1f}% margin.", icon=":material/info:")

a, b = st.columns([3, 2])
prod = an.breakdown(df, "product")
with a.container(border=True, key="card_2"):
    h, c = st.columns([2, 1])
    h.subheader("Products")
    by = c.selectbox("Rank by", ["Profit", "Sales", "Margin"], label_visibility="collapsed")
    field = {"Profit": "profit", "Sales": "sales", "Margin": "margin_pct"}[by]
    top = prod.sort_values(field, ascending=False).head(12)
    ui.chart(ui.hbar(top.index, top[field], "{:.1f}%" if by == "Margin" else sym + "{:,.0f}"), "prod")
with b.container(border=True, key="card_3"):
    st.subheader("Profit by category")
    c = an.breakdown(df, "category")
    ui.chart(ui.hbar(c.index, c["profit"], sym + "{:,.0f}"), "cat")
    st.subheader("Profit by region")
    c = an.breakdown(df, "region")
    ui.chart(ui.hbar(c.index, c["profit"], sym + "{:,.0f}"), "reg")

a, b = st.columns(2)
with a.container(border=True, key="card_4"):
    st.subheader("Why did profit change?")
    opts = [x for x in m.index[1:] if an.explain_change(df, x)][::-1]
    if opts:
        pick = st.selectbox("Month", opts, format_func=lambda x: f"{x:%B %Y}")
        e = an.explain_change(df, pick)
        fig = go.Figure(go.Waterfall(x=[e["previous_month"], "Sales effect", "Margin effect", e["month"]],
                                     y=[e["previous_profit"], e["sales_effect"], e["margin_effect"], e["profit"]],
                                     measure=["absolute", "relative", "relative", "total"], text=[money(v) for v in
                                     (e["previous_profit"], e["sales_effect"], e["margin_effect"], e["profit"])], textposition="outside",
                                     increasing_marker_color=ui.BLUE, decreasing_marker_color="#ec4647", totals_marker_color=ui.GREY,
                                     connector_line_color="#cfd8d5", cliponaxis=False, hovertemplate="%{x}: %{text}<extra></extra>"))
        ui.chart(ui.style(fig, 290, money=sym).update_layout(margin_t=30), "bridge")
        st.caption("Sales effect: selling more or less at the old margin. Margin effect: earning more or less on each sale.")
    else:
        st.caption("Two consecutive months with sales are needed.")
with b.container(border=True, key="card_5"):
    st.subheader("Discounts and margin")
    d = an.discount_effect(df)
    if d:
        lv = d["levels"]
        fig = go.Figure(go.Bar(x=[f"{x * 100:g}%" for x in lv.index], y=lv["margin_pct"], marker=dict(color=ui.BLUE, cornerradius=4),
                               text=[f"{v:.1f}%" for v in lv["margin_pct"]], textposition="outside", cliponaxis=False,
                               customdata=lv["orders"], hovertemplate="%{x} discount: %{text} margin, %{customdata} orders<extra></extra>"))
        ui.style(fig, 290).update_xaxes(title="Discount given", type="category")
        ui.chart(fig.update_yaxes(ticksuffix="%", title="Margin"), "disc")
        way = "less" if d["margin_points_per_10pct_discount"] < 0 else "more"
        st.caption(f"Each 10 points of discount goes with about {abs(d['margin_points_per_10pct_discount']):.1f} points {way} margin. "
                   f"Discount explains {d['r2'] * 100:.0f}% of the variation between orders.")
    else:
        st.caption("Not enough discounted orders in this selection.")

with st.expander("Product table"):
    st.dataframe(prod.reset_index().rename(columns=lambda c: c.replace("_pct", " %").replace("_", " ").capitalize()).round(1), hide_index=True, width="stretch")
