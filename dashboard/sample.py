"""Made-up infotainment test data for trying the dashboard. Every value is invented.

Stories to look for in it:
- a phone (Bluetooth hands-free) regression on real benches in images 2026.12.3 and
  2026.12.4, defect DEF-201, fixed in 2026.12.5;
- smartphone projection and voice lag behind on automation;
- a few test cases added to the scope during the cycle.
"""

import random
from datetime import date, timedelta

import pandas as pd

from dashboard.data import (
    CASE_COLUMNS,
    MILESTONE_COLUMNS,
    RESULT_COLUMNS,
    Workbook,
    clean_milestones,
    clean_results,
    clean_test_cases,
)

# feature: (ID prefix, share automated, typical duration in seconds, test case titles)
FEATURES: dict[str, tuple[str, float, int, list[str]]] = {
    "navigation": (
        "NAV",
        0.75,
        80,
        [
            "Route to a typed address",
            "Reroute after a missed turn",
            "Show live traffic on the map",
            "Search a point of interest by category",
            "Guide through a tunnel without GPS",
            "Switch the map between day and night",
            "Resume guidance after an ignition cycle",
            "Show lane guidance at a junction",
        ],
    ),
    "media": (
        "MED",
        0.80,
        40,
        [
            "Play a USB playlist",
            "Stream audio over Bluetooth",
            "Show album art and track metadata",
            "Resume the last source after a restart",
            "Shuffle and repeat a playlist",
            "Browse a folder tree of 1,000 files",
            "Duck media during a navigation prompt",
            "Adjust the equaliser per source",
        ],
    ),
    "phone": (
        "PHN",
        0.60,
        60,
        [
            "Pair a phone over Bluetooth",
            "Place a call from the contacts list",
            "Answer an incoming call from the steering wheel",
            "Download the phone book",
            "Read an incoming SMS aloud",
            "Switch a call between car and handset",
            "Reconnect the last phone on start-up",
            "Show the recent calls list",
        ],
    ),
    "smartphone-projection": (
        "PRJ",
        0.35,
        95,
        [
            "Start Apple CarPlay over USB",
            "Start Android Auto wirelessly",
            "Hand audio focus back from projection",
            "Show projection navigation on the cluster",
            "Reconnect projection after a phone call",
            "Switch between two projected phones",
        ],
    ),
    "voice": (
        "VOI",
        0.40,
        50,
        [
            "Start a voice session with the wake word",
            "Call a contact by voice",
            "Set a navigation destination by voice",
            "Change the radio station by voice",
            "Recognise speech with the windows open",
            "Cancel a voice session with the button",
        ],
    ),
    "radio": (
        "RAD",
        0.70,
        30,
        [
            "Tune an FM station",
            "Receive a DAB station with metadata",
            "Store and recall a preset",
            "Follow a station between DAB and FM",
            "Interrupt for a traffic announcement",
            "Scan the band for stations",
        ],
    ),
    "climate-ui": (
        "CLI",
        0.50,
        25,
        [
            "Set the driver temperature",
            "Turn on the rear window heater",
            "Change the fan speed from the touch screen",
            "Show the climate pop-up on a hard key",
            "Sync the passenger zone to the driver",
        ],
    ),
    "connectivity": (
        "CON",
        0.55,
        120,
        [
            "Join a Wi-Fi hotspot",
            "Share the car hotspot with a phone",
            "Download an over-the-air update",
            "Install an update and roll it back",
            "Keep the cloud connection through a dead zone",
            "Sync the calendar from the cloud",
        ],
    ),
}

CYCLE_START = date(2026, 11, 30)
DAYS = 29
BASELINE = date(2026, 11, 15)
MILESTONES = [
    (date(2026, 12, 4), "Feature freeze", "no"),
    (date(2026, 12, 11), "RC1", "no"),
    (date(2026, 12, 12), "DEF-201 phone regression", "yes"),
    (date(2026, 12, 18), "Code freeze", "no"),
    (date(2026, 12, 24), "RC2", "no"),
    (date(2027, 1, 8), "Release", "no"),
]


def image_for(day: int) -> str:
    return f"2026.12.{day // 4}"


def _test_cases(rng: random.Random) -> list[list[object]]:
    rows: list[list[object]] = []
    for feature, (prefix, share, _, titles) in FEATURES.items():
        for number, title in enumerate(titles, start=1):
            added = BASELINE
            if rng.random() < 0.1:
                added = CYCLE_START + timedelta(days=rng.randrange(5, 20))
            if rng.random() < share:
                status = "automated"
                automated_on: date | None = min(
                    added + timedelta(days=rng.randrange(0, 40)), CYCLE_START + timedelta(days=27)
                )
            else:
                status = rng.choices(["in progress", "planned", "manual"], [0.35, 0.4, 0.25])[0]
                automated_on = None
            priority = rng.choices(["P1", "P2", "P3"], [0.3, 0.5, 0.2])[0]
            rows.append(
                [f"IVI-{prefix}-{number:03}", feature, title, priority, status, added, automated_on]
            )
    return rows


def _results(rng: random.Random, cases: pd.DataFrame) -> list[list[object]]:
    rows: list[list[object]] = []
    durations = {feature: values[2] for feature, values in FEATURES.items()}
    for day in range(DAYS):
        today = pd.Timestamp(CYCLE_START + timedelta(days=day))
        image = image_for(day)
        for case in cases.itertuples():
            added, automated_on = (
                pd.Timestamp(str(case.added)),
                pd.Timestamp(str(case.automated_on)),
            )
            if added > today:
                continue
            automated = case.automation_status == "automated" and automated_on <= today
            if automated:
                runs = ["virtual", "real"]
            elif day >= 2 and rng.random() < 0.05:
                runs = ["real"]  # manual execution on a bench
            else:
                runs = []
            for target in runs:
                failure = 0.03 if target == "virtual" else 0.06
                if (
                    case.feature == "phone"
                    and target == "real"
                    and image
                    in {
                        "2026.12.3",
                        "2026.12.4",
                    }
                ):
                    failure = 0.55
                draw = rng.random()
                if draw < 0.02:
                    result = "skipped"
                elif draw < 0.02 + failure:
                    result = "failed"
                else:
                    result = "passed"
                defect = ""
                if result == "failed" and rng.random() < 0.7:
                    defect = "DEF-201" if failure > 0.5 else f"DEF-{100 + rng.randrange(40)}"
                duration = durations[str(case.feature)] * (1 if automated else 4)
                rows.append(
                    [
                        today,
                        image,
                        target,
                        case.feature,
                        case.test_id,
                        result,
                        round(rng.lognormvariate(0, 0.25) * duration, 1),
                        defect,
                    ]
                )
    return rows


def generate(seed: int = 42) -> Workbook:
    rng = random.Random(seed)
    cases = clean_test_cases(pd.DataFrame(_test_cases(rng), columns=CASE_COLUMNS))
    results = clean_results(pd.DataFrame(_results(rng, cases), columns=RESULT_COLUMNS))
    milestones = clean_milestones(pd.DataFrame(MILESTONES, columns=MILESTONE_COLUMNS))
    return Workbook(results, cases, milestones)
