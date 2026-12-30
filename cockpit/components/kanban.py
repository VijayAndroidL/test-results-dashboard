"""Kanban board of improvements: one column per status, one card per improvement."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from components.theme import badge
from core.frames import iter_rows


def board(
    items: pd.DataFrame,
    columns: list[str],
    statuses: list[str],
    on_move: Callable[[int, str], None],
) -> None:
    """Render `columns` side by side. A card's status select calls on_move(id, new_status)."""
    for column, status in zip(st.columns(len(columns)), columns, strict=True):
        cards = items[items["status"] == status]
        with column:
            st.markdown(f"**{status}** · {len(cards)}")
            if cards.empty:
                st.caption("Nothing here.")
            for card in iter_rows(cards):
                with st.container(border=True):
                    st.markdown(f"**{card.title}**")
                    st.markdown(
                        " ".join(
                            part
                            for part in (
                                badge(str(card.priority)),
                                badge(str(card.ai_type)) if card.ai_type != "None" else "",
                                f":gray-badge[{card.effort}]",
                            )
                            if part
                        )
                    )
                    st.caption(
                        f"{card.gate} · {card.owner or 'no owner'} · due {card.due_sprint or '—'}  \n"
                        f"Saves {card.expected_saving_h_per_sprint:g} h/sprint (expected)"
                    )
                    st.selectbox(
                        "Move to",
                        statuses,
                        index=statuses.index(status),
                        key=f"move-{card.id}",
                        label_visibility="collapsed",
                        on_change=_moved,
                        args=(int(card.id), on_move),
                    )


def _moved(record_id: int, on_move: Callable[[int, str], None]) -> None:
    on_move(record_id, str(st.session_state[f"move-{record_id}"]))
