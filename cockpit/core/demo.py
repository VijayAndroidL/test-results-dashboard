"""Clearly fake demo data for a first look. Every name and number is invented."""

import random
from datetime import date, timedelta

import pandas as pd

from core.calculations import plan_sprints
from core.config import Config

DEMO = "[DEMO] "
OWNERS = ["Alex", "Sam", "Kim", "Robin", "Jo"]

FEATURES = [
    ("Media playback", "Android", "QA"),
    ("Bluetooth phone", "Android", "QA"),
    ("Navigation routing", "Android", "QA"),
    ("Voice assistant", "Android", "QA"),
    ("Smartphone projection", "Android", "QA"),
    ("Instrument cluster gauges", "QNX", "QA"),
    ("Cluster warning lamps", "QNX", "QA"),
    ("Boot time", "QNX", "API"),
    ("Diagnostics service", "QNX", "API"),
    ("Over-the-air update", "Linux", "API"),
    ("Telematics connectivity", "Linux", "API"),
    ("Device farm reservation", "All", "API"),
    ("Image flashing", "All", "API"),
    ("Virtual target start-up", "All", "QA"),
    ("Session management", "All", "API"),
    ("Log collection", "Linux", "None"),
    ("Climate control UI", "Android", "QA"),
    ("Camera and parking view", "QNX", "None"),
]

VSM = [
    # stage, step, mode, process h, wait h, %C&A, pain, AI idea, ai type, future p, future w
    (
        "Intake",
        "Receive image build from CI",
        "Partly automated",
        0.5,
        6,
        95,
        "Build notes arrive by email",
        "Summarise build notes",
        "Assist",
        0.2,
        1,
    ),
    (
        "Intake",
        "Flash image on device farm",
        "Partly automated",
        1.5,
        8,
        90,
        "Waiting for free devices",
        "",
        "None",
        1.0,
        3,
    ),
    (
        "Plan",
        "Select test scope for the build",
        "Manual",
        3,
        4,
        80,
        "Scope chosen from memory",
        "Suggest scope from code changes",
        "Agent",
        1,
        1,
    ),
    ("Execute", "Run API framework suite", "Automated", 2, 2, 98, "", "", "None", None, 1),
    (
        "Execute",
        "Run QA framework UI suite",
        "Partly automated",
        6,
        3,
        85,
        "Flaky UI locators",
        "Propose locator fixes",
        "Assist",
        4,
        2,
    ),
    (
        "Execute",
        "Manual exploratory tests",
        "Manual",
        12,
        6,
        75,
        "No test charter",
        "Draft test charters",
        "Assist",
        10,
        4,
    ),
    (
        "Analyse",
        "Triage failures",
        "Manual",
        5,
        10,
        70,
        "Logs spread across repos",
        "Cluster failures and suggest root cause",
        "Agent",
        2,
        4,
    ),
    (
        "Report",
        "Write test report",
        "Manual",
        3,
        12,
        85,
        "Copy and paste into slides",
        "Generate report draft",
        "Assist",
        0.5,
        2,
    ),
]

IMPROVEMENTS = [
    ("One inventory of test artifacts", 3, "None", 6, "M", "High", "Phase 1 Consolidate", "Done", 7.5),
    ("Single results report", 8, "None", 5, "M", "High", "Phase 1 Consolidate", "Done", 4.0),
    ("Shared test case template", 3, "None", 3, "S", "Medium", "Phase 2 Standardize", "In progress", None),
    ("Stable UI locator rules", 5, "None", 4, "M", "High", "Phase 2 Standardize", "Approved", None),
    ("Failure clustering assistant", 7, "Agent", 8, "L", "High", "Phase 3 AI agents", "Idea", None),
    ("Report draft generator", 8, "Assist", 2.5, "S", "Medium", "Phase 3 AI agents", "Idea", None),
    ("Build notes summary", 1, "Assist", 1, "S", "Low", "Phase 3 AI agents", "Rejected", None),
]

OPEN_POINTS = [
    ("Device farm access for new team members", "Access", "High", "Blocked"),
    ("Decide owner of the QA framework repository", "Decision", "High", "Open"),
    ("Virtual target images older than two weeks", "Environment", "Medium", "In progress"),
    ("Test results stored in three places", "Tooling", "Medium", "Open"),
    ("No definition of done for automation", "Process", "Medium", "Closed"),
    ("Risk: release sprint overlaps holidays", "Risk", "Low", "Open"),
    ("License for load test tool", "Tooling", "Low", "Closed"),
    ("Flaky Wi-Fi on bench 3", "Environment", "Medium", "Open"),
]

METRICS = [
    ("Automation coverage", "Automated features / all features", 25, 60, "%", "Cockpit features table"),
    (
        "Manual test effort",
        "Manual hours per sprint, features not automated",
        160,
        80,
        "h/sprint",
        "Cockpit features table",
    ),
    ("Lead time per build", "Process + wait time through the value stream", 95, 45, "h", "Value stream map"),
    ("Escaped defects", "Defects found after release per release", 12, 4, "count", "Defect tracker export"),
]


def generate(config: Config, today: date, seed: int = 7) -> dict[str, pd.DataFrame]:
    rng = random.Random(seed)
    first = today - timedelta(days=30)
    sprints = plan_sprints(first, 8, config.sprints.length_days, config.sprints.release_length_days, per_release=4)
    sprints["goal"] = [f"{DEMO}Sprint goal {i + 1}" for i in range(len(sprints))]
    names = sprints["name"].tolist()

    features = []
    for index, (name, cluster, framework) in enumerate(FEATURES):
        status = rng.choices(config.lists.automation_status, [0.35, 0.25, 0.4])[0]
        features.append(
            {
                "name": f"{DEMO}{name}",
                "cluster": cluster,
                "framework": framework,
                "automation_status": status,
                "priority": rng.choice(config.lists.priorities),
                "manual_effort_h_per_sprint": 0 if status == "Automated" else rng.choice([2, 4, 6, 8, 12, 16]),
                "automation_effort_h": rng.choice([8, 16, 24, 40]),
                "owner": OWNERS[index % len(OWNERS)],
                "target_sprint": "" if status == "Automated" else rng.choice(names[1:5]),
                "image_build": f"demo-build-{rng.randint(100, 140)}",
                "ai_approach": "",
                "notes": "Demo data",
            }
        )

    steps = []
    for number, (stage, step, mode, p, w, ca, pain, ai, ai_type, fp, fw) in enumerate(VSM, start=1):
        steps.append(
            {
                "step_no": number,
                "process_step": f"{DEMO}{step}",
                "stage": stage,
                "owner": OWNERS[number % len(OWNERS)],
                "cluster": "All",
                "framework": "API" if "API" in step else ("QA" if "QA" in step or "UI" in step else "None"),
                "process_time_h": p,
                "wait_time_h": w,
                "pct_complete_accurate": ca,
                "mode": mode,
                "frequency_per_sprint": rng.choice([2, 5, 10]),
                "people_involved": rng.choice([1, 2, 3]),
                "pain_point": pain,
                "ai_opportunity": ai,
                "ai_type": ai_type,
                "priority": rng.choice(config.lists.priorities),
                "future_process_time_h": fp,
                "future_wait_time_h": fw,
                "notes": "Demo data",
            }
        )

    improvements = []
    for title, step_no, ai_type, saving, effort, priority, gate, status, measured in IMPROVEMENTS:
        improvements.append(
            {
                "title": f"{DEMO}{title}",
                "linked_vsm_step": step_no,
                "problem": "Demo problem statement",
                "ai_type": ai_type,
                "data_needed": "Demo: test logs" if ai_type != "None" else "",
                "guardrail": "A person reviews every suggestion" if ai_type != "None" else "",
                "expected_saving_h_per_sprint": saving,
                "effort": effort,
                "priority": priority,
                "gate": gate,
                "status": status,
                "owner": rng.choice(OWNERS),
                "due_sprint": names[0] if status == "Done" else rng.choice(names[1:4]),
                "measured_result": measured,
                "pdca_plan": "",
                "pdca_do": "",
                "pdca_check": "",
                "pdca_act": "",
            }
        )

    points = []
    for index, (title, category, priority, status) in enumerate(OPEN_POINTS):
        raised = today - timedelta(days=rng.randint(2, 45))
        due = raised + timedelta(days=rng.randint(5, 30))
        points.append(
            {
                "title": f"{DEMO}{title}",
                "description": "Demo open point",
                "category": category,
                "priority": priority,
                "owner": OWNERS[index % len(OWNERS)],
                "raised_by": rng.choice(OWNERS),
                "raised_date": raised,
                "due_date": due,
                "status": status,
                "linked_item": "",
                "resolution": "Demo resolution" if status == "Closed" else "",
                "closed_date": min(due, today) if status == "Closed" else None,
            }
        )

    metrics = []
    for kpi, definition, baseline, target, unit, source in METRICS:
        for weeks_ago, share in ((6, 0.0), (4, 0.25), (2, 0.4), (0, 0.55)):
            metrics.append(
                {
                    "kpi": f"{DEMO}{kpi}",
                    "definition": definition,
                    "baseline_value": baseline,
                    "target_value": target,
                    "current_value": round(baseline + (target - baseline) * share, 1),
                    "unit": unit,
                    "source": source,
                    "owner": rng.choice(OWNERS),
                    "measured_on": today - timedelta(weeks=weeks_ago),
                }
            )

    return {
        "sprints": sprints,
        "features": pd.DataFrame(features),
        "vsm_steps": pd.DataFrame(steps),
        "improvements": pd.DataFrame(improvements),
        "open_points": pd.DataFrame(points),
        "metrics_baseline": pd.DataFrame(metrics),
    }
