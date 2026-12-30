from datetime import date

import pandas as pd
import pytest

from components import vsm_diagram
from core import demo
from core import filters as flt
from core.ai import GuardrailError, NoOpAssistant, Suggestion, check_suggestion, get_assistant
from core.config import Config
from core.services import blocked_improvements


def test_assistant_is_disabled_and_does_nothing() -> None:
    assistant = get_assistant()
    assert isinstance(assistant, NoOpAssistant)
    assert not assistant.enabled
    assert assistant.suggestions_for({"step_no": 1}) == []
    assert assistant.summarise_open_points([]) == ""


@pytest.mark.parametrize(
    "changes",
    [{"status": "Done"}, {"status": "passed"}, {"status": "Closed"}, {"done": True}, {"_delete": True}],
)
def test_ai_may_not_finish_pass_or_delete(changes: dict[str, object]) -> None:
    with pytest.raises(GuardrailError):
        check_suggestion(Suggestion(table="improvements", record_id=1, changes=changes))


def test_ai_may_suggest() -> None:
    suggestion = Suggestion(table="improvements", changes={"title": "Cluster failures", "status": "Idea"})
    assert check_suggestion(suggestion) is suggestion


TODAY = date(2026, 1, 15)


@pytest.fixture
def data(config: Config) -> dict[str, pd.DataFrame]:
    return demo.generate(config, TODAY)


def test_cluster_filter_keeps_items_for_all_clusters(data: dict[str, pd.DataFrame]) -> None:
    result = flt.features(data["features"], flt.Filters(cluster="QNX"), data["sprints"])
    assert set(result["cluster"]) == {"QNX", "All"}


def test_release_filter_keeps_its_sprints(data: dict[str, pd.DataFrame]) -> None:
    allowed = flt.sprint_names(flt.Filters(release="Release 1"), data["sprints"])
    assert allowed == {"Sprint 1", "Sprint 2", "Sprint 3", "Sprint 4"}
    result = flt.features(data["features"], flt.Filters(release="Release 2"), data["sprints"])
    assert set(result["target_sprint"]) <= {"Sprint 5", "Sprint 6", "Sprint 7", "Sprint 8"}


def test_owner_filter_on_open_points(data: dict[str, pd.DataFrame]) -> None:
    result = flt.open_points(data["open_points"], flt.Filters(owner="Alex"), data["sprints"])
    assert set(result["owner"]) == {"Alex"}


def test_demo_data_is_marked(data: dict[str, pd.DataFrame]) -> None:
    assert data["features"]["name"].str.startswith("[DEMO] ").all()
    assert data["open_points"]["title"].str.startswith("[DEMO] ").all()


def test_blocked_and_late_improvements() -> None:
    improvements = pd.DataFrame(
        [
            {"id": 1, "title": "A", "status": "Approved", "due_sprint": "S1"},
            {"id": 2, "title": "B", "status": "Idea", "due_sprint": "S2"},
            {"id": 3, "title": "C", "status": "Done", "due_sprint": "S1"},
        ]
    )
    points = pd.DataFrame([{"status": "Blocked", "linked_item": "I2 B"}, {"status": "Open", "linked_item": "I1 A"}])
    sprints = pd.DataFrame([{"name": "S1", "end_date": date(2026, 1, 1)}, {"name": "S2", "end_date": date(2026, 2, 1)}])
    result = blocked_improvements(improvements, points, sprints, TODAY)
    assert dict(zip(result["id"], result["reason"], strict=True)) == {
        1: "due sprint S1 has ended",
        2: "blocked by an open point",
    }


def test_vsm_figure_has_one_clickable_point_per_step(data: dict[str, pd.DataFrame], config: Config) -> None:
    figure = vsm_diagram.figure(data["vsm_steps"], config, "future", selected=2)
    assert list(figure.data[0].customdata) == list(range(1, 9))
    assert any("Supplier" in str(a.text) for a in figure.layout.annotations)
    event = {"selection": {"points": [{"curve_number": 0, "customdata": 3}]}}
    assert vsm_diagram.selected_step(event) == 3
    assert vsm_diagram.selected_step({"selection": {"points": []}}) is None
