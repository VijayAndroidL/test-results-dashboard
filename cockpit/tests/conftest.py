from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import Engine

from core.config import CONFIG_PATH, Config, load_config
from core.db import make_engine


@pytest.fixture
def config() -> Config:
    return load_config(CONFIG_PATH)


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    return make_engine(tmp_path / "cockpit.db")


def step(
    no: int,
    process: float,
    wait: float,
    ca: float = 100,
    mode: str = "Manual",
    future_process: float | None = None,
    future_wait: float | None = None,
    **extra: object,
) -> dict[str, object]:
    row: dict[str, object] = {
        "step_no": no,
        "process_step": f"Step {no}",
        "stage": "",
        "owner": "",
        "cluster": "All",
        "framework": "API",
        "process_time_h": process,
        "wait_time_h": wait,
        "pct_complete_accurate": ca,
        "mode": mode,
        "frequency_per_sprint": 1,
        "people_involved": 1,
        "pain_point": "",
        "ai_opportunity": "",
        "ai_type": "None",
        "priority": "High",
        "future_process_time_h": future_process,
        "future_wait_time_h": future_wait,
        "notes": "",
    }
    row.update(extra)
    return row


def steps_frame(*rows: dict[str, object]) -> pd.DataFrame:
    frame = pd.DataFrame(list(rows))
    for column in ("future_process_time_h", "future_wait_time_h"):
        frame[column] = frame[column].astype(float)
    return frame
