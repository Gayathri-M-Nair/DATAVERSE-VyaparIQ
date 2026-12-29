import streamlit as st

from vyapariq import state, ui

df, q = state.sales()
ui.page("Data and quality", "What was in your file, what was corrected, and what is missing.")
ui.kpi_row([("Rows in file", q.raw_rows, "", ""), ("Rows used", q.clean_rows, "", ""), ("Duplicates removed", q.duplicates_removed, "identical rows", ""),
            ("Unusable rows", q.invalid_rows, "bad date, quantity or amount", "")])
notes = [f"Missing {k.replace('_', ' ')}: {v} {'row' if v == 1 else 'rows'}. Kept as unknown, not guessed." for k, v in q.missing.items()]
notes += [f"Unusually large order: {b['order_id']}, {b['quantity']:.0f} × {b['product']}. Counted in sales, left out of demand forecasts." for b in q.bulk_orders]
notes.append(f"Dates were read as {q.date_format.replace('%d', 'DD').replace('%m', 'MM').replace('%Y', 'YYYY').replace('%b', 'Mon')}.")
if state.is_bundled():
    notes.append("Every month has exactly 10 orders and each product sells only in alternate months, which suggests the data is synthetic.")
    notes.append("The products are technology, furniture and office supplies. They are shown as they are, not renamed as groceries.")
st.subheader("Findings")
st.markdown("\n".join(f"- {n}" for n in notes))
st.subheader("Not in your file")
missing = {"customer_id": "**Customer ID or name:** needed for retention and RFM.", "discount": "**Discount:** needed for discount analysis.",
           "category": "**Category:** needed to match your products to the local market."}
st.markdown("\n".join(f"- {t}" for k, t in missing.items() if k in q.absent_columns) + "\n- **Stock and lead times:** added on the Inventory page, which starts with marked sample values.\n"
            "- **Rent, salaries, tax and other expenses:** profit here is order-level profit, not net profit.")
st.subheader("Cleaned data")
clean = df.drop(columns=["month", "bulk"])
st.dataframe(clean, hide_index=True, width="stretch", column_config={"date": st.column_config.DateColumn("date", format="DD MMM YYYY")})
st.download_button("Download cleaned data", clean.to_csv(index=False), "clean_sales.csv", "text/csv")
