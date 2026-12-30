"""AI assist interface. DISABLED in this version: no model is called.

An approved model can be plugged in later by implementing `AIAssistant`. Whatever the model
returns passes through `check_suggestion`, so AI can only suggest: it can never set a status
to Done or Passed and can never delete records. A person always applies a suggestion.
"""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

FORBIDDEN_STATUSES = {"done", "passed", "closed"}


class Suggestion(BaseModel):
    """A proposed change for a person to review. It is never applied automatically."""

    table: str
    record_id: int | None = None  # None proposes a new record
    changes: dict[str, Any] = Field(default_factory=dict)
    rationale: str = ""


class GuardrailError(ValueError):
    pass


def check_suggestion(suggestion: Suggestion) -> Suggestion:
    """Reject anything an AI is not allowed to propose."""
    if suggestion.changes.get("_delete"):
        raise GuardrailError("AI may not delete records.")
    for column, value in suggestion.changes.items():
        if column in {"status", "gate_passed", "done"} and str(value).strip().lower() in (
            FORBIDDEN_STATUSES | {"true", "1", "yes"}
        ):
            raise GuardrailError(f"AI may not set {column} to {value!r}; a person decides that.")
    return suggestion


class AIAssistant(ABC):
    enabled: bool = False
    name: str = "none"

    @abstractmethod
    def suggest_improvements(self, vsm_step: dict[str, Any]) -> list[Suggestion]:
        """Propose improvements for one value stream step."""

    @abstractmethod
    def summarise_open_points(self, points: list[dict[str, Any]]) -> str:
        """Draft a short summary for a meeting."""

    def suggestions_for(self, vsm_step: dict[str, Any]) -> list[Suggestion]:
        """The only entry point the app uses: every suggestion is checked first."""
        return [check_suggestion(s) for s in self.suggest_improvements(vsm_step)]


class NoOpAssistant(AIAssistant):
    """The default: does nothing, calls nothing."""

    def suggest_improvements(self, vsm_step: dict[str, Any]) -> list[Suggestion]:
        return []

    def summarise_open_points(self, points: list[dict[str, Any]]) -> str:
        return ""


def get_assistant() -> AIAssistant:
    """Replace with an approved implementation once one exists."""
    return NoOpAssistant()
