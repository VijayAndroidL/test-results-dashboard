# CQuence Loop Test Cockpit

A local Streamlit app for an automotive test team. It covers automation planning, the value stream map, continuous improvement with gates, open points and KPIs.

- Everything is stored in one SQLite file, `data/cockpit.db`.
- The app makes no network calls and sends no telemetry.
- AI assist is present but disabled.

## Setup

Use Python 3.11 or later.

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

On Windows you can double-click `run.bat`. It creates the environment on first use and then starts the app.

## Run

```bat
.venv\Scripts\python -m streamlit run app.py
```

Open http://localhost:8501. The server listens on this computer only (`.streamlit/config.toml`).

To get a first look, load the demo data. Either use **Data & Settings → Demo data**, or run:

```bat
.venv\Scripts\python scripts\seed.py --demo
```

Demo rows are invented and their names start with `[DEMO]`. Loading the demo data replaces all current data.

## Pages

| Page | What it does |
| --- | --- |
| Home | KPI cards for lead time, PCE, coverage by cluster, manual effort, open points and the current sprint. Mini charts. A "needs attention" list. |
| Automation Planning | Editable features table with filters and search. Coverage heat map. Sprint capacity check. "Automate next" score. Excel and CSV export. |
| Value Stream Map | The map: supplier, steps, customer, queues, information flow, kaizen bursts and the timeline ladder. Current, Future or Both. Click a box to edit that step. |
| Continuous Improvement | Kanban board. Gate checklists ("gates, not dates"). Expected vs measured savings. PDCA panel. |
| Open Point Tracker | Badges and overdue highlighting. Quick add. Bulk status update. Charts. Meeting mode with dated minutes. |
| Metrics | Baseline, target and current value per KPI, with trend and RAG status. |
| Data & Settings | Excel import and export. Backup and restore. Sprints. Config lists. Demo data. Audit log. |

The sidebar filters (release, sprint, cluster, owner) apply to every page. Every edit is saved only when you press **Save changes**, and is written to the audit log with the name in **Your name**.

## How the numbers are calculated

The code is in `core/calculations.py`. Each card in the app also explains its number.

- **Lead time** is the sum of process time and wait time over all value stream steps.
- **PCE** (process cycle efficiency) is process time divided by lead time.
- **Rolled %C&A** is the product of each step's % complete and accurate.
- **Future state** uses `future_*` times where they are set, and the current time otherwise.
- **Coverage** is features with status `Automated` divided by all features. `Partly automated` is shown separately and never counts as automated.
- **Manual effort** is `manual_effort_h_per_sprint` summed over features that are not `Automated`.
- **Automate next score** is the priority weight (from `config.yaml`) times the manual hours per sprint.
- **Sprint capacity** is `team_capacity_h` scaled by sprint length, so a 21-day release sprint gets 1.5 times the capacity of a 14-day sprint.
- **Releases** are derived from sprints: a release ends with a sprint marked `is_release_sprint`.
- **Overdue** means the point is not `Closed` and its due date is before today.
- **Ageing buckets** are 0-7, 8-14, 15-30 and 30+ days since the point was raised, counting points that are not closed.
- **Gates**: a gate passes only when all of its criteria are ticked and the previous gate has passed.
- **RAG**: Green means the target is reached, Amber means better than baseline, Red means no better than baseline.

## Excel import format

Download the template from **Data & Settings → Import**, or run `python scripts\seed.py --template template.xlsx`.

Column names must match the database fields exactly; they are the same as in `core/models.py`. Leave out `id` and the system columns.

| Sheet | Table | Required |
| --- | --- | --- |
| VSM steps | vsm_steps | yes |
| Coverage | features | yes |
| AI opportunities | improvements | yes |
| Metrics | metrics_baseline | yes |
| Open points | open_points | optional |
| Sprints | sprints | optional |

How an import works:

1. The app checks every sheet first and shows a preview.
2. It reports each problem with its Excel row number, for example a value that is not in the config lists or a negative number.
3. Optional columns that are missing are left empty.
4. Nothing is saved until the workbook has no problems and you press **Import**.

The import has two modes: **replace** (replaces the imported tables) or **append** (adds rows).

**Export full workbook** writes the same sheets, plus Gate checks, Meeting notes and the Audit log, so an export can be imported again.

## Changes to the brief's data model

- `features.automation_effort_h`: the estimate used by the sprint capacity check.
- `improvements.pdca_plan/do/check/act`: the PDCA panel. `measured_result` holds hours saved per sprint.
- `gate_checks`: the ticked gate criteria. The criteria themselves are in `config.yaml`.
- `meeting_notes`: minutes from meeting mode.
- The pages are in `app_pages/`, not `pages/`. Streamlit treats a folder named `pages/` as its older multipage mode, which conflicts with `st.navigation`.
- The VSM toggle is Current, Future or **Both**. Both shows the current state above the future state, because the map is too wide to show two states side by side.

## AI assist (disabled)

`core/ai.py` defines an abstract `AIAssistant` with a no-op implementation. The button in the app is disabled.

To use an approved model later, implement `AIAssistant` and return it from `get_assistant()`. Every suggestion passes through `check_suggestion`, which rejects:

- setting a status to Done, Passed or Closed
- ticking a gate
- deleting records

AI may only suggest; a person applies every change.

## Development

```bat
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m mypy
```

The tests cover:

- lead time, PCE and %C&A, checked against hand calculations
- coverage, ageing, gate status, RAG, capacity and savings
- audit entries, and edits that survive a restart
- an Excel round trip
- the AI guardrails
- every page rendering, both empty and with demo data
- sidebar filters, and a Kanban move that is saved and audited

## Configuration

`config.yaml` holds:

- sprint lengths and team capacity
- the clusters, frameworks and status lists
- priority weights
- gate criteria
- colours

You can edit most of these on **Data & Settings → Settings**. If you remove a value from a list, rows that still use it will fail validation the next time they are saved.
