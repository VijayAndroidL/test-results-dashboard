"""Run the real app headless with Streamlit's test runner."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parents[1] / "app.py")
PAGES = ["Overview", "Automation", "Progress", "Failures", "Data"]


def start() -> AppTest:
    app = AppTest.from_file(APP, default_timeout=60)
    app.run()
    assert not app.exception, app.exception
    return app


def test_sample_data_is_labelled() -> None:
    app = start()
    assert any("Sample data" in block.value for block in app.markdown)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_without_errors(page: str) -> None:
    app = start()
    app.switch_page(f"app_pages/{page.lower()}.py")
    app.run()
    assert not app.exception, app.exception
    assert not app.error
    assert app.title[0].value == page


def test_filters_change_the_figures() -> None:
    app = start()
    before = app.metric[1].value
    app.multiselect[1].select("phone").run()  # feature filter
    assert not app.exception
    assert app.metric[1].value != before


def test_an_empty_selection_shows_a_message_not_an_error() -> None:
    app = start()
    app.multiselect[2].select("2026.12.7").run()  # an image that only exists later
    first = app.date_input[0].value
    assert isinstance(first, tuple) and len(first) == 2
    app.date_input[0].set_value((first[0], first[0])).run()
    assert not app.exception
    assert app.info, "expected a 'no results' message"
