"""VyaparIQ. Run with: streamlit run app.py"""
from html import escape

import streamlit as st
from dotenv import load_dotenv

from vyapariq import state, ui
from vyapariq.data import ROOT

load_dotenv(ROOT / ".env")
st.set_page_config(page_title="VyaparIQ", page_icon="📊", layout="wide")
st.html(ui.CSS)

setup = st.Page("views/onboarding.py", title="Business setup", icon=":material/storefront:")
dashboard = st.Page("views/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True)
profile = state.profile()

if profile is None:
    nav = st.navigation([setup], position="hidden")
else:
    nav = st.navigation({
        "Your business": [
            dashboard,
            st.Page("views/forecasts.py", title="Forecasts", icon=":material/trending_up:"),
            st.Page("views/stock.py", title="Inventory", icon=":material/inventory_2:"),
            st.Page("views/customer_insights.py", title="Customers", icon=":material/groups:")],
        "Your market": [st.Page("views/local_market.py", title="Local market", icon=":material/location_on:")],
        "Decide": [st.Page("views/ai_advisor.py", title="Business advisor", icon=":material/forum:")],
        "Settings": [setup, st.Page("views/data_quality.py", title="Data and quality", icon=":material/fact_check:")]})
    if st.session_state.pop("setup_done", False):
        st.switch_page(dashboard)
    st.logo(ROOT / "assets" / "logo.svg", size="large")
    with st.sidebar:
        st.html(f'<div class="side">{escape(profile["name"])}<br>{escape(profile["industry"])}'
                f'<br>{escape(profile["place"])}</div>')
nav.run()
