"""Streamlit glue: config, the database engine, cached table reads and the sidebar."""

import os
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st
from pydantic import ValidationError
from sqlalchemy import Engine

from core import repository
from core.calculations import releases
from core.config import CONFIG_PATH, Config, load_config
from core.db import make_engine
from core.filters import Filters

ALL = "All"


def config_path() -> Path:
    """COCKPIT_CONFIG overrides the file, for tests and separate setups."""
    return Path(os.environ.get("COCKPIT_CONFIG", CONFIG_PATH))


def config() -> Config:
    try:
        return load_config(config_path())
    except (OSError, ValueError, ValidationError) as error:
        st.error(f"config.yaml could not be read: {error}")
        st.stop()
        raise


def database_path() -> Path:
    """COCKPIT_DB overrides the database path in config.yaml."""
    override = os.environ.get("COCKPIT_DB")
    return Path(override) if override else config().database_file()


@st.cache_resource(show_spinner=False)
def _engine(path: str) -> Engine:
    return make_engine(Path(path))


def engine() -> Engine:
    return _engine(str(database_path()))


@st.cache_data(show_spinner=False)
def _read(path: str, table: str) -> pd.DataFrame:
    return repository.read_table(_engine(path), table)


def table(name: str) -> pd.DataFrame:
    return _read(str(database_path()), name)


def invalidate() -> None:
    """Call after every write so the next read sees it."""
    _read.clear()


def today() -> date:
    return date.today()


def user() -> str:
    name = str(st.session_state.get("user", "")).strip()
    return name or config().app.default_user


def filters() -> Filters:
    value = st.session_state.get("filters")
    return value if isinstance(value, Filters) else Filters()


def _choice(label: str, options: list[str], key: str) -> str:
    picked = st.selectbox(label, [ALL, *options], key=key)
    return "" if picked == ALL else str(picked)


def sidebar() -> None:
    """Global filters and the name written to the audit log. Runs before every page."""
    settings = config()
    sprints = table("sprints")
    with st.sidebar:
        st.text_input(
            "Your name",
            value=settings.app.default_user,
            key="user",
            help="Written to updated_by and the audit log with every change.",
        )
        st.subheader("Filters", divider="gray")
        labels = releases(sprints)
        release = _choice("Release", sorted(set(labels.values()), key=_release_number), "f_release")
        sprint_options = [name for name, rel in labels.items() if not release or rel == release]
        sprint = _choice("Sprint", sprint_options, "f_sprint")
        cluster = _choice("Cluster", settings.lists.clusters, "f_cluster")
        owner = _choice("Owner", owners(), "f_owner")
        chosen = Filters(release, sprint, cluster, owner)
        st.session_state["filters"] = chosen
        if chosen.active():
            st.caption("Filtering: " + " · ".join(chosen.active()))


def _release_number(label: str) -> int:
    digits = "".join(ch for ch in label if ch.isdigit())
    return int(digits) if digits else 0


def owners() -> list[str]:
    names: set[str] = set()
    for name in ["features", "vsm_steps", "improvements", "open_points"]:
        frame = table(name)
        if not frame.empty:
            names |= {value for value in frame["owner"] if value}
    return sorted(names)


def empty_state(what: str) -> None:
    st.info(
        f"No {what} yet. Add rows in the table below, import a workbook on **Data & Settings**, "
        "or load the demo data there for a first look.",
        icon=":material/lightbulb:",
    )
