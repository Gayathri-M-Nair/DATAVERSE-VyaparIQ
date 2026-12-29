import io

import numpy as np
import pandas as pd
import streamlit as st

from vyapariq import inventory as iv, state, ui
from vyapariq.data import DataError
from vyapariq.state import money

ui.page("Inventory", "What to reorder, how much, and where money is stuck in slow stock.")
df, _ = state.sales()
if note := st.session_state.pop("inv_note", None):
    (st.success if note[0] else st.warning)(note[1])


def store(inv):
    ok = state.save_inventory(inv)
    st.session_state["inv_version"] = st.session_state.get("inv_version", 0) + 1
    st.session_state["inv_note"] = (ok, "Stock settings saved. They will still be here after a refresh." if ok else
                                    "Saved for this session only: the app can't write to its folder, so a refresh will lose these changes.")
    st.rerun()


inv = state.inventory()
table = state.stock()
samples = 0 if table is None else int((~table["is_own"]).sum())
if samples:
    st.warning(f"**{samples} of {len(table)} products use sample values.** The sales dataset has no stock or lead times, so those numbers are invented to show "
               "how this page works. They are grey or marked “Sample”, and the advisor ignores them. Replace them below.", icon=":material/science:")
elif table is not None:
    st.success("All stock levels and lead times here were entered by you.", icon=":material/verified:")

with st.expander("Edit stock, reorder thresholds and lead times", expanded=bool(samples) or table is None):
    cur = iv.for_editing(inv, df["product"].unique())
    v = st.session_state.get("inv_version", 0)
    shown = cur.assign(confirm=False)
    num = st.column_config.NumberColumn
    edited = st.data_editor(shown, hide_index=True, width="stretch", key=f"inv_edit_{v}", disabled=["product", "stock_source", "lead_source"],
                            height=38 + 35 * len(shown) if len(shown) <= 15 else "auto", column_config={
        "product": "Product", "stock_on_hand": num("In stock", min_value=0), "on_order": num("On order", min_value=0),
        "reorder_threshold": num("Reorder threshold", min_value=0, help="Reorder when stock falls to this level. Leave blank to use the calculated level."),
        "lead_time_days": num("Lead time (days)", min_value=0, help="Days from ordering to delivery."),
        "stock_source": st.column_config.TextColumn("Stock source"), "lead_source": st.column_config.TextColumn("Lead time source"),
        "confirm": st.column_config.CheckboxColumn("Confirm", help="Tick if a sample value happens to match your real one.")})
    st.caption("A value becomes “Yours” when you change it, or tick “Confirm”. Everything else keeps its source.")
    a, b, _ = st.columns([1, 1, 2])
    if a.button("Save changes", type="primary", disabled=edited.equals(shown), width="stretch"):
        try:
            store(iv.apply_edits(cur, edited.drop(columns="confirm"), edited["confirm"]))
        except DataError as e:
            st.error(str(e))
    if state.saved_file("inventory") is not None:
        with b.popover("Reset", width="stretch"):
            st.write("This deletes the stock settings you saved" + (" and brings back the sample values." if state.is_bundled() else "."))
            if st.button("Delete my stock settings"):
                state.save_file("inventory", None)
                st.session_state["inv_version"] = v + 1
                st.rerun()
    st.divider()
    up = st.file_uploader("Or upload an inventory CSV", type="csv", help="Columns: product, stock_on_hand, lead_time_days. Optional: on_order, reorder_threshold. "
                          "Uploaded values count as yours.")
    if up and st.session_state.get("inv_upload") != up.file_id:
        st.session_state["inv_upload"] = up.file_id
        try:
            store(iv.read_inventory(io.BytesIO(up.getvalue())).assign(stock_source=iv.OWN, lead_source=iv.OWN))
        except DataError as e:
            st.error(str(e))
    template = pd.DataFrame({"product": sorted(df["product"].unique()), "stock_on_hand": "", "on_order": "", "reorder_threshold": "", "lead_time_days": ""})
    st.download_button("Download a blank template with your products", template.to_csv(index=False), "inventory_template.csv", "text/csv")

if table is None:
    st.info("Your sales file has no stock levels. Fill in the table above to see alerts and reorder quantities.")
    st.stop()
levels, p = list(iv.SERVICE_Z), state.profile()
level = st.segmented_control("Protection against running out", levels, default=p.get("service_level", "95%"), required=True,
                             help="Higher protection means more safety stock.")
if level != p.get("service_level", "95%"):
    state.save_profile({**p, "service_level": level})
    table = state.stock()


def count(status):
    rows = table[table["status"] == status]
    s = int((~rows["is_own"]).sum())
    return status, len(rows), f"{s} from sample values" if s else "from your values", ""


def total(col):
    s = table.loc[~table["is_own"], col].sum()
    return money(table[col].sum()), f"{money(s)} of this is sample" if s else "from your values, at past unit cost"


ui.kpi_row([count("Out of stock"), count("Low stock"), count("Overstock"), count("Healthy"), ("Reorder cost", *total("reorder_cost"), "")])


def bars(rows, col, fmt, key, color):
    ui.chart(ui.hbar([i if own else f"{i} (sample)" for i, own in zip(rows.index, rows["is_own"])], rows[col], fmt,
                     color=[color if own else ui.GREY for own in rows["is_own"]]), key)


a, b = st.columns(2)
with a.container(border=True, key="card_order"):
    st.subheader("Order these")
    r = table[table["reorder_qty"] > 0].sort_values(["is_own", "reorder_qty"], ascending=False)
    if r.empty:
        st.success("Nothing to reorder.")
    else:
        bars(r, "reorder_qty", "{:.0f} units", "re", ui.BLUE)
        mine = r[r["is_own"]]
        st.download_button("Download purchase list", mine[["stock_on_hand", "reorder_point", "reorder_qty", "reorder_cost"]].round(2).to_csv(), "purchase_list.csv", "text/csv",
                           disabled=mine.empty, help="Includes only products with your own stock and lead time.")
with b.container(border=True, key="card_slow"):
    st.subheader("Slow stock")
    o = table[table["status"] == "Overstock"].sort_values(["is_own", "excess_value"], ascending=False)
    if o.empty:
        st.success("No overstock.")
    else:
        bars(o, "excess_value", p["currency"] + "{:,.0f}", "ov", ui.ORANGE)
        st.caption("Value of units beyond what you are likely to need, at cost.")

st.subheader("All products")
show = table.reset_index()
show["status"] = [f"{ui.STATUS[s][1]} {s}" for s in show["status"]]
show["source"] = ["Yours" if o else "Sample" if (s, l) == (iv.SAMPLE, iv.SAMPLE) else "Part sample" for o, s, l in zip(show["is_own"], show["stock_source"], show["lead_source"])]
show["days_cover"] = show["days_cover"].replace(np.inf, np.nan)
show["rule"] = np.where(show["reorder_threshold"].notna(), "Your threshold", "Calculated")
st.dataframe(show[["product", "source", "status", "stock_on_hand", "on_order", "days_cover", "reorder_point", "rule", "reorder_qty", "lead_time_days"]], hide_index=True, width="stretch",
             height=38 + 35 * len(show) if len(show) <= 15 else "auto",
             column_config={"product": "Product", "source": "Source", "status": "Status", "stock_on_hand": "In stock", "on_order": "On order",
                            "days_cover": num("Days of cover", format="%.0f"), "reorder_point": num("Reorder point", format="%.0f"), "rule": "Set by",
                            "reorder_qty": num("Order quantity", format="%.0f"), "lead_time_days": "Lead time (days)"})
with st.expander("How this is calculated"):
    st.markdown("- **Daily demand:** the three-month product forecast from your real sales, per day.\n- **Safety stock:** service factor × day-to-day variation × √lead time.\n"
                "- **Reorder point:** your threshold if you set one; otherwise daily demand × lead time + safety stock.\n"
                "- **Order quantity:** enough for the lead time plus 30 days, less what you have and what is on order.\n"
                "- **Overstock:** more than 120 days of cover.\n- **Unit cost:** (sales − profit) ÷ quantity from your own orders.")
