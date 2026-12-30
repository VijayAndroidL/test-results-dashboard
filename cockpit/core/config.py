"""Load, validate and save config.yaml."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.yaml"


class AppSettings(BaseModel):
    title: str = "CQuence Loop Test Cockpit"
    database_path: str = "data/cockpit.db"
    default_user: str = "tester"


class SprintSettings(BaseModel):
    length_days: int = Field(14, gt=0)
    release_length_days: int = Field(21, gt=0)
    team_capacity_h: float = Field(120, ge=0)


class Lists(BaseModel):
    clusters: list[str]
    frameworks: list[str]
    automation_status: list[str]
    priorities: list[str]
    vsm_modes: list[str]
    ai_types: list[str]
    efforts: list[str]
    gates: list[str]
    improvement_status: list[str]
    open_point_categories: list[str]
    open_point_status: list[str]

    @model_validator(mode="after")
    def _no_empty_lists(self) -> "Lists":
        for name, values in self:
            if not values or any(not str(value).strip() for value in values):
                raise ValueError(f"lists.{name} must hold at least one non-empty value")
            if len(set(values)) != len(values):
                raise ValueError(f"lists.{name} has duplicate values")
        return self


class Config(BaseModel):
    app: AppSettings = AppSettings()
    sprints: SprintSettings = SprintSettings()
    lists: Lists
    priority_weights: dict[str, float]
    gate_criteria: dict[str, list[str]]
    colours: dict[str, str | dict[str, str]]

    @model_validator(mode="after")
    def _consistent(self) -> "Config":
        missing = set(self.lists.priorities) - set(self.priority_weights)
        if missing:
            raise ValueError(f"priority_weights is missing: {', '.join(sorted(missing))}")
        unknown = set(self.gate_criteria) - set(self.lists.gates)
        if unknown:
            raise ValueError(f"gate_criteria names unknown gates: {', '.join(sorted(unknown))}")
        return self

    def colour(self, name: str) -> str:
        value = self.colours.get(name, "#8a8a8a")
        return value if isinstance(value, str) else "#8a8a8a"

    def status_colours(self) -> dict[str, str]:
        value = self.colours.get("status", {})
        return value if isinstance(value, dict) else {}

    def database_file(self) -> Path:
        path = Path(self.app.database_path)
        return path if path.is_absolute() else ROOT / path


def load_config(path: Path = CONFIG_PATH) -> Config:
    return Config.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def save_config(config: Config, path: Path = CONFIG_PATH) -> None:
    text = yaml.safe_dump(config.model_dump(), sort_keys=False, allow_unicode=True, width=100)
    path.write_text(text, encoding="utf-8", newline="\n")
