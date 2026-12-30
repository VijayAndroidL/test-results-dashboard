"""Small DataFrame helpers."""

from collections.abc import Iterator
from typing import Any

import pandas as pd


def iter_rows(frame: pd.DataFrame) -> Iterator[Any]:
    """Iterate rows as named tuples. Typed Any: a cell can hold any type, and the type
    checker cannot know which per column."""
    return frame.itertuples()
