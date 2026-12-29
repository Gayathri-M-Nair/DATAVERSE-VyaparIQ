import plotly.graph_objects as go
import streamlit as st

from vyapariq import customers as cu, state, ui
from vyapariq.state import money

df, quality = state.sales()
sym = state.profile()["currency"]
ui.page("Customers", "Which groups buy, how they buy, and who comes back.")
seg = cu.segment_profile(df)
top, best = seg.index[0], seg["margin_pct"].idxmax()
ui.kpi_row([("Largest segment", top, f"{money(seg.loc[top, 'sales'])} in sales", ""),
            ("Best margin", best, f"{seg.loc[best, 'margin_pct']:.1f}%", ""), ("Segments", len(seg), "from the sales file", "")])
a, b = st.columns(2)
with a.container(border=True, key="card_6"):
    st.subheader("Sales by segment")
    ui.chart(ui.hbar(seg.index, seg["sales"], sym + "{:,.0f}"), "ss")
with b.container(border=True, key="card_7"):
    st.subheader("Margin by segment")
    ui.chart(ui.hbar(seg.index, seg["margin_pct"], "{:.1f}%", color=ui.AQUA), "sm")
st.dataframe(seg.reset_index()[["segment", "orders", "avg_order", "units_per_order", "avg_discount_pct", "top_category", "days_since_last_order"]], hide_index=True, width="stretch",
             column_config={"segment": "Segment", "orders": "Orders", "avg_order": st.column_config.NumberColumn("Average order", format=f"{sym}%.0f"),
                            "units_per_order": st.column_config.NumberColumn("Units per order", format="%.1f"),
                            "avg_discount_pct": st.column_config.NumberColumn("Average discount", format="%.1f%%"), "top_category": "Top category",
                            "days_since_last_order": "Days since last order"})

st.header("Order types")
res = cu.order_types(df)
if res is None:
    st.info("At least 30 orders with known discounts are needed.")
else:
    d, p, sil = res
    a, b = st.columns(2)
    with a.container(border=True, key="card_8"):
        st.subheader("Profit by order type")
        ui.chart(ui.hbar(p.index, p["profit"], sym + "{:,.0f}"), "ot")
    with b.container(border=True, key="card_9"):
        st.subheader("Margin by order type")
        ui.chart(ui.hbar(p.index, p["margin_pct"], "{:.1f}%", color=ui.AQUA), "om")
    st.caption(f"K-Means groups orders by size, discount and margin. The groups overlap (silhouette {sil:.2f} out of 1), so read them as tendencies.")

st.header("Retention and RFM")
if not cu.has_customers(df):
    st.info("**Not available: this sales file doesn't say who bought what.** Retention and RFM need a customer ID or name on each order, "
            "to tell a returning customer from a new one. Nothing is estimated in its place.", icon=":material/info:")
    st.markdown(f"- **Columns checked:** {', '.join(quality.columns)}\n"
                "- **Customer Segment** is a group shared by many buyers, so it can't stand in for a person.\n"
                "- **To switch this on:** add a “Customer ID” or “Customer Name” column and upload the file in Business setup. A phone or loyalty number works.")
    st.stop()
known = df["customer_id"].notna().mean() * 100
st.caption(f"Based on the “{quality.customer_field}” column, filled in for {known:.0f}% of rows. Rows without a customer are left out.")
table, s = cu.rfm(df)
ui.kpi_row([("Customers", s["customers"], "with at least one order", ""), ("Repeat rate", f"{s['repeat_rate_pct']:.0f}%", "ordered more than once", ""),
            ("Active", f"{s['active_90d_pct']:.0f}%", "ordered in the last 90 days", ""), ("At risk", s["at_risk"], "used to buy often, now quiet", "")])
a, b = st.columns([2, 3])
with a.container(border=True, key="card_10"):
    st.subheader("Customer groups")
    g = table["group"].value_counts()
    ui.chart(ui.hbar(g.index, g.values, "{:.0f}"), "rg")
with b.container(border=True, key="card_11"):
    st.subheader("Recency and spending")
    fig = go.Figure(go.Scatter(x=table["recency_days"], y=table["monetary"], mode="markers", marker=dict(size=11, color=ui.BLUE, opacity=.75, line=dict(color="#fff", width=2)),
                               text=table.index, customdata=table["group"], hovertemplate="%{text} (%{customdata})<br>%{x} days since last order<br>" + sym + "%{y:,.0f} spent<extra></extra>"))
    ui.chart(ui.style(fig, 250, money=sym).update_xaxes(title="Days since last order"), "rs")
st.dataframe(table.reset_index().rename(columns={"customer_id": "Customer", "frequency": "Orders", "monetary": "Spent", "recency_days": "Days since last order", "group": "Group"}), hide_index=True, width="stretch")
