"""Global sidebar filters: release, sprint, cluster, owner. Empty means "all"."""

from dataclasses import dataclass

import pandas as pd

from core.calculations import releases


@dataclass(frozen=True)
class Filters:
    release: str = ""
    sprint: str = ""
    cluster: str = ""
    owner: str = ""

    def active(self) -> list[str]:
        return [f"{name}: {value}" for name, value in vars(self).items() if value]


def sprint_names(filters: Filters, sprints: pd.DataFrame) -> set[str] | None:
    """Sprints the release/sprint filters allow, or None when neither is set."""
    if filters.sprint:
        return {filters.sprint}
    if filters.release:
        labels = releases(sprints)
        return {name for name, release in labels.items() if release == filters.release}
    return None


def _cluster(frame: pd.DataFrame, cluster: str) -> pd.Series:
    # Items for "All" clusters apply to every cluster, so they stay visible.
    return frame["cluster"].isin([cluster, "All"])


def features(frame: pd.DataFrame, filters: Filters, sprints: pd.DataFrame) -> pd.DataFrame:
    keep = pd.Series(True, index=frame.index)
    if filters.cluster:
        keep &= _cluster(frame, filters.cluster)
    if filters.owner:
        keep &= frame["owner"] == filters.owner
    allowed = sprint_names(filters, sprints)
    if allowed is not None:
        keep &= frame["target_sprint"].isin(allowed)
    return frame[keep]


def vsm_steps(frame: pd.DataFrame, filters: Filters) -> pd.DataFrame:
    """Steps have no sprint, so only cluster and owner apply."""
    keep = pd.Series(True, index=frame.index)
    if filters.cluster:
        keep &= _cluster(frame, filters.cluster)
    if filters.owner:
        keep &= frame["owner"] == filters.owner
    return frame[keep]


def improvements(frame: pd.DataFrame, filters: Filters, sprints: pd.DataFrame, steps: pd.DataFrame) -> pd.DataFrame:
    """Cluster comes from the linked VSM step; improvements without one stay visible."""
    keep = pd.Series(True, index=frame.index)
    if filters.owner:
        keep &= frame["owner"] == filters.owner
    allowed = sprint_names(filters, sprints)
    if allowed is not None:
        keep &= frame["due_sprint"].isin(allowed)
    if filters.cluster and not steps.empty:
        cluster_of = steps.set_index("step_no")["cluster"].to_dict()
        linked = frame["linked_vsm_step"].map(cluster_of)
        keep &= linked.isna() | linked.isin([filters.cluster, "All"])
    return frame[keep]


def open_points(frame: pd.DataFrame, filters: Filters, sprints: pd.DataFrame) -> pd.DataFrame:
    """Sprint filters keep points due inside the chosen sprints; cluster does not apply."""
    keep = pd.Series(True, index=frame.index)
    if filters.owner:
        keep &= frame["owner"] == filters.owner
    allowed = sprint_names(filters, sprints)
    if allowed is not None:
        chosen = sprints[sprints["name"].isin(allowed)]
        if chosen.empty:
            return frame.iloc[0:0]
        start, end = chosen["start_date"].min(), chosen["end_date"].max()
        keep &= frame["due_date"].map(lambda d: d is not None and start <= d <= end)
    return frame[keep]
