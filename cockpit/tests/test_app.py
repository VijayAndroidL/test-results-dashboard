"""Every page renders without errors, empty and with demo data, and follows the sidebar filters."""

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.config import CONFIG_PATH, load_config
from core.db import make_engine
from core.services import load_demo

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["home", "automation", "value_stream", "improvement", "open_points", "metrics", "settings"]


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    path = tmp_path / "cockpit.db"
    monkeypatch.setenv("COCKPIT_DB", str(path))
    config_copy = tmp_path / "config.yaml"
    config_copy.write_text(CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setenv("COCKPIT_CONFIG", str(config_copy))
    yield path


def _app() -> AppTest:
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)


def _demo(path: Path) -> None:
    engine = make_engine(path)
    load_demo(engine, load_config(), "test", date.today())
    engine.dispose()


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_empty(database: Path, page: str) -> None:
    app = _app()
    app.run()
    app.switch_page(f"app_pages/{page}.py").run()
    assert not app.exception, app.exception


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_with_demo_data(database: Path, page: str) -> None:
    _demo(database)
    app = _app()
    app.run()
    app.switch_page(f"app_pages/{page}.py").run()
    assert not app.exception, app.exception


def _metric(app: AppTest, label: str) -> str:
    return next(m.value for m in app.metric if m.label == label)


def test_home_follows_sidebar_filters(database: Path) -> None:
    _demo(database)
    app = _app()
    app.run()
    assert _metric(app, "Automation coverage")
    app.sidebar.selectbox(key="f_cluster").select("QNX").run()
    assert not app.exception
    assert app.sidebar.caption[0].value == "Filtering: cluster: QNX"
    assert any(m.label == "Coverage QNX" for m in app.metric)
    assert not any(m.label == "Coverage Android" for m in app.metric)
    app.sidebar.selectbox(key="f_release").select("Release 2").run()
    assert not app.exception


def test_moving_a_kanban_card_saves_and_audits(database: Path) -> None:
    _demo(database)
    app = _app()
    app.run()
    app.switch_page("app_pages/improvement.py").run()
    card = next(s for s in app.selectbox if s.key and s.key.startswith("move-") and s.value == "Idea")
    record_id = int(card.key.split("-")[1])
    card.select("Approved").run()
    assert not app.exception
    from core.repository import read_table

    engine = make_engine(database)
    row = read_table(engine, "improvements").set_index("id").loc[record_id]
    assert row["status"] == "Approved"
    log = read_table(engine, "audit_log")
    assert ((log["record_id"] == record_id) & (log["field"] == "status") & (log["new_value"] == "Approved")).any()
