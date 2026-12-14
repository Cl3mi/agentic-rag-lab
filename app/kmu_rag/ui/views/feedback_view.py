"""Feedback page: statistics over ratings; row-level data only for managers.

RBAC: feedback rows contain the answer text and the role it was generated for, and answers given
to a manager may hold manager-only content. Therefore:

* ``manager``: statistics over all rows plus the full row table (incl. answers).
* ``user``: statistics only, computed over the rows of role ``user`` alone. No row table and never
  any row of another (or missing) role: fail closed.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from kmu_rag import feedback
from kmu_rag.ui import theme
from kmu_rag.ui.components import ROUTE_LABELS
from kmu_rag.ui.state import ROLE_LABELS, current_role


def visible_rows(rows: list[dict], role: str) -> list[dict]:
    """Rows the role may take part in: managers all, everyone else only rows of their own role."""
    if role == "manager":
        return rows
    return [r for r in rows if r.get("role") == role]


def render() -> None:
    role = current_role()
    theme.hero("Qualitätssicherung", "Feedback zu Antworten",
               "Bewertungen der Nutzer:innen, aufgeschlüsselt nach Route.", chips=[("Rolle", ROLE_LABELS[role])])
    rows = visible_rows(feedback.load(), role)
    s = feedback.stats(rows)
    if role != "manager":
        st.caption("Statistik über Bewertungen Ihrer eigenen Rolle. Einzelne Antworten und Kommentare "
                   "sind Manager:innen vorbehalten.")
    with st.container(key="feedback_stats"):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Bewertungen", s["total"])
        c2.metric("👍 hilfreich", s["up"])
        c3.metric("👎 nicht hilfreich", s["down"])
        c4.metric("Zustimmung", f"{s['up_share']:.0%}" if s["up_share"] is not None else "–")
        if s["by_route"]:
            chart = pd.DataFrame(
                [{"Route": ROUTE_LABELS.get(route, route), "👍": v["up"], "👎": v["down"]}
                 for route, v in s["by_route"].items()]).set_index("Route")
            st.bar_chart(chart, stack=False)
    if role != "manager":
        return
    with st.container(key="feedback_table"):
        if not rows:
            st.info("Noch kein Feedback vorhanden.")
            return
        columns = ["ts", "rating", "role", "route", "preset", "question", "comment", "answer"]
        table = pd.DataFrame(rows).reindex(columns=columns)
        table["rating"] = table["rating"].map({"up": "👍", "down": "👎"})
        st.dataframe(table.sort_values("ts", ascending=False), hide_index=True, use_container_width=True)
