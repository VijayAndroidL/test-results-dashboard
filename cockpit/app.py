"""CQuence Loop Test Cockpit. Run with: streamlit run app.py"""

import streamlit as st

from components import state

settings = state.config()
st.set_page_config(page_title=settings.app.title, page_icon=":material/speed:", layout="wide")

pages = [
    st.Page("app_pages/home.py", title="Home", icon=":material/dashboard:", default=True),
    st.Page("app_pages/automation.py", title="Automation Planning", icon=":material/smart_toy:"),
    st.Page("app_pages/value_stream.py", title="Value Stream Map", icon=":material/account_tree:"),
    st.Page("app_pages/improvement.py", title="Continuous Improvement", icon=":material/autorenew:"),
    st.Page("app_pages/open_points.py", title="Open Point Tracker", icon=":material/checklist:"),
    st.Page("app_pages/metrics.py", title="Metrics", icon=":material/monitoring:"),
    st.Page("app_pages/settings.py", title="Data & Settings", icon=":material/settings:"),
]
state.sidebar()
with st.sidebar:
    st.caption("Runs locally. No network calls, no telemetry. AI assist is disabled.")
st.navigation(pages).run()
