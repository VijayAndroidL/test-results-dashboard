"""Test results dashboard. Run with: streamlit run app.py"""

import io

import streamlit as st

from dashboard import metrics, sample, theme, views
from dashboard.data import DataError, Workbook, load_workbook, template

st.set_page_config(page_title="Test dashboard", page_icon=":material/monitoring:", layout="wide")
st.markdown(theme.CSS, unsafe_allow_html=True)


@st.cache_data(show_spinner="Reading the workbook...")
def read_upload(content: bytes) -> Workbook:
    return load_workbook(io.BytesIO(content))


@st.cache_data
def read_sample() -> Workbook:
    return sample.generate()


with st.sidebar:
    st.header("Data")
    upload = st.file_uploader("Excel workbook (.xlsx)", type=["xlsx"])
    st.download_button(
        "Download the template",
        template(),
        file_name="test_dashboard_template.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    st.caption(
        "Sheets: `results` (required), `test_cases` and `milestones` (optional). "
        "The template shows every column."
    )
    st.caption("An uploaded file stays in this browser session and is not saved.")

if upload is None:
    workbook, is_sample = read_sample(), True
else:
    try:
        workbook, is_sample = read_upload(upload.getvalue()), False
    except DataError as error:
        st.error("This workbook cannot be used. Fix these and upload it again:")
        st.markdown("\n".join(f"- {problem}" for problem in error.problems))
        st.stop()

if is_sample:
    st.markdown(
        '<div class="sample-banner"><b>Sample data.</b> Made-up infotainment results; every '
        "value is invented. Upload your own workbook in the sidebar.</div>",
        unsafe_allow_html=True,
    )

results = workbook.results
first, last = results["date"].min().date(), results["date"].max().date()
row = st.columns([2, 1, 2, 1])
chosen = row[0].date_input(
    "Dates", value=(first, last), min_value=first, max_value=last, format="DD/MM/YYYY"
)
start, end = chosen if isinstance(chosen, tuple) and len(chosen) == 2 else (first, last)
targets = row[1].multiselect("Target", sorted(results["target"].unique()), placeholder="All")
features = row[2].multiselect("Feature", sorted(results["feature"].unique()), placeholder="All")
images = row[3].multiselect("Image", sorted(results["image"].unique()), placeholder="All")

filters = metrics.Filters(start, end, tuple(targets), tuple(features), tuple(images))
st.session_state["context"] = views.Context(
    workbook=workbook,
    results=metrics.apply(results, filters),
    previous=metrics.previous_period(results, filters),
    cases=None
    if workbook.test_cases is None
    else metrics.apply_to_cases(workbook.test_cases, filters),
    filters=filters,
)

page = st.navigation(
    [
        st.Page(
            "app_pages/overview.py", title="Overview", icon=":material/monitoring:", default=True
        ),
        st.Page("app_pages/automation.py", title="Automation", icon=":material/smart_toy:"),
        st.Page("app_pages/progress.py", title="Progress", icon=":material/trending_down:"),
        st.Page("app_pages/failures.py", title="Failures", icon=":material/error:"),
        st.Page("app_pages/data.py", title="Data", icon=":material/table:"),
    ]
)
page.run()
