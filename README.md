# Test results dashboard

A Streamlit dashboard for test results kept in Excel: pass rates, automation status by
feature, burn-down and burn-up of the test cycle, failures and flaky tests. Milestones such
as RC1 or a known regression appear as markers on every time chart.

It opens with made-up infotainment data (navigation, media, phone, smartphone projection,
voice, radio, climate and connectivity), so you can try it before using your own workbook.

![Pass rate by day, with milestone markers](docs/images/pass_rate.png)

| Automation status by feature | Burn-down to the release |
| --- | --- |
| ![Automation status by feature](docs/images/automation.png) | ![Burn-down](docs/images/burn_down.png) |

*All images show the made-up sample data.*

## Pages

| Page | Shows |
| --- | --- |
| Overview | Pass rate, executions, failures and automation coverage, each compared with the period before; pass rate by day per target; results by feature |
| Automation | Coverage, status by feature (automated, in progress, planned, manual), automation burn-up against the growing scope |
| Progress | Test cycle burn-down against an ideal line to the release, and burn-up against the scope |
| Failures | Most frequent failures with their defects, failures with no defect, flaky tests |
| Data | The filtered rows as tables, and a download in the same Excel format |

The filters above the charts (dates, target, feature, image) apply to every page.

## Run it on your computer

You need Python 3.12 or newer. On Windows, double-click **`run.bat`**. The first start sets
everything up, which takes a few minutes; later starts take seconds. The dashboard opens at
<http://localhost:8501> and only this computer can reach it. Close the window to stop it.

From a terminal instead (Windows PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py --server.address localhost
```

On Linux or macOS, use `.venv/bin/python` in place of `.venv\Scripts\python`.

If the page says it failed to load, the dashboard is not running: start it again and keep its
window open.

Upload a workbook in the sidebar. The file stays in that browser session and is not saved.

## Excel format

Download the template from the sidebar, or start from
[data/sample_infotainment.xlsx](data/sample_infotainment.xlsx). Sheet and column names are
matched without regard to case or spaces. If something is wrong, the dashboard lists every
problem by sheet and row.

**`results`** (required): one row per test execution.

| Column | Example | Notes |
| --- | --- | --- |
| date | 2026-12-01 | |
| image | 2026.12.0 | Software build that was tested |
| target | virtual | For example `virtual` or `real` |
| feature | media | |
| test_id | IVI-MED-001 | |
| result | passed | `passed`, `failed` or `skipped` (`pass`, `fail`, `skip` also work) |
| duration_s | 42.5 | Optional |
| defect | DEF-201 | Optional; the defect a failure is linked to |

**`test_cases`** (optional): one row per test case. Needed for the Automation page and for
an accurate scope on the Progress page.

| Column | Example | Notes |
| --- | --- | --- |
| test_id | IVI-MED-001 | Unique |
| feature | media | |
| title | Play a USB playlist | Optional |
| priority | P1 | Optional |
| automation_status | automated | `automated`, `in progress`, `planned` or `manual` |
| added | 2026-11-15 | Optional; when the case joined the scope |
| automated_on | 2026-12-03 | Optional; when it became automated |

**`milestones`** (optional): events drawn as markers on the time charts.

| Column | Example | Notes |
| --- | --- | --- |
| date | 2026-12-11 | |
| label | RC1 | |
| highlight | yes | Optional; `yes` draws the marker in red and bold |

How the figures are worked out:

- **Pass rate** is passed / (passed + failed). Skipped runs are left out.
- **Burn-down and burn-up:** a test case is done on the first day it passes in the selected
  period. The ideal line falls from the starting scope to zero on the deadline: the first
  milestone named "release" after the period, else the last milestone.
- **Flaky** means a test both passed and failed on the same image and target.

## Put it online with Streamlit Community Cloud

1. Sign in at <https://share.streamlit.io> with your GitHub account.
2. Choose **Create app**, then this repository, branch `main` and file `app.py`.
3. Open the app's **Settings > Sharing** and choose who can view it. Check this before you
   upload real data: a public app can be opened by anyone with the link.

Each push to `main` updates the app.

## Develop

```powershell
pip install -r requirements-dev.txt
pytest                # unit tests and the app itself, run headless
ruff check . ; ruff format . ; mypy
python scripts/make_sample.py   # rebuild data/sample_infotainment.xlsx
```

| Path | Contents |
| --- | --- |
| `run.bat` | Double-click start for Windows |
| `app.py` | Entry point: data source, filters, navigation |
| `app_pages/` | One file per page |
| `dashboard/data.py` | Reads and checks the workbook |
| `dashboard/metrics.py` | All figures, without any Streamlit code |
| `dashboard/charts.py` | Altair charts and milestone markers |
| `dashboard/theme.py` | Colours and styling |
| `dashboard/sample.py` | The made-up sample data |
| `tests/` | Tests for the data, the metrics and the running app |

Colours come from a palette checked for colour-blind readers. A target or status keeps its
colour when filters change, and every colour also has a text label.

## Test Cockpit

The [cockpit/](cockpit/) folder holds a separate app: the CQuence Loop Test Cockpit. It covers automation planning, a value stream map, continuous improvement, open points and KPIs. It has its own requirements, tests and README; see [cockpit/README.md](cockpit/README.md).

## License

[BSD 2-Clause ("Simplified")](LICENSE)
