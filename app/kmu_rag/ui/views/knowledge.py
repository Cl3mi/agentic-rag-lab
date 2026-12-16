"""Wissensbasis page: upload with role selection, manual sync with diff summary, indexed sources.

Permission decisions (documented here on purpose):

* Both roles may upload. Only ``manager`` chooses the audience of an upload (everyone, or
  manager-only). An upload by ``user`` is always visible to both roles: a user can neither narrow
  it to manager-only nor widen anything, and the chosen roles are only ever a narrowing of
  sources.yaml anyway (see ``AccessPolicy.roles_for``).
* Only ``manager`` may delete, and only uploads (never the connector-managed sources).
* The indexed-sources table and the delete list show only sources the CURRENT role may see: the
  index metadata AND the live ``AccessPolicy`` (with the uploaded flag) must both allow the role,
  so a stale index can never reveal a source whose rule was narrowed since.
* Text from documents is shown in a dataframe (no markdown/HTML evaluation); messages built from
  file names are escaped.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime

import pandas as pd
import streamlit as st

from kmu_rag.access import AccessPolicy
from kmu_rag.ingestion.store import get_store
from kmu_rag.ingestion.sync import get_sync_service
from kmu_rag.ingestion.uploads import delete_upload, list_uploads, save_upload
from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES
from kmu_rag.ui import theme
from kmu_rag.ui.components import TYPE_ICONS, TYPE_LABELS
from kmu_rag.ui.state import ROLE_LABELS, current_preset, current_role, md_escape, role_badge

log = logging.getLogger(__name__)


def _run_sync() -> None:
    with st.spinner("Synchronisiere Quellen und aktualisiere Embeddings …"):
        try:
            st.session_state["sync_reports"] = get_sync_service().run_now()
            st.session_state["sync_at"] = datetime.now()
        except Exception:
            log.exception("sync failed")
            st.error("Die Synchronisation ist fehlgeschlagen. Bitte Protokoll prüfen und erneut versuchen.")


def _last_index_write(index_key: str) -> datetime | None:
    folder = get_settings().var_dir / "index" / index_key
    files = [p for p in folder.glob("*") if p.is_file()] if folder.exists() else []
    return datetime.fromtimestamp(max(p.stat().st_mtime for p in files)) if files else None


def _render_reports(role: str) -> None:
    with st.container(key="sync_report"):
        reports = st.session_state.get("sync_reports")
        if not reports:
            return
        st.markdown(f"**Ergebnis der Synchronisation ({st.session_state['sync_at']:%H:%M:%S})**")
        if role != "manager":
            # counts cover the whole index (incl. manager-only sources), so only a generic line
            st.markdown("Synchronisation abgeschlossen.")
            return
        for r in reports:
            st.markdown(f"Index `{md_escape(r.index_key)}`: **{len(r.added)}** neu · **{len(r.updated)}** "
                        f"geändert · **{len(r.removed)}** entfernt · {r.chunks} Abschnitte · {r.ms} ms")
            for label, ids in (("➕ neu", r.added), ("✏️ geändert", r.updated), ("➖ entfernt", r.removed)):
                if ids:
                    st.caption(f"{label}: " + md_escape(", ".join(ids[:15]) + (" …" if len(ids) > 15 else "")))


def _visible_uploads(role: str) -> list[dict]:
    return [u for u in list_uploads() if role in u["roles"]]


def _sources_table(index_key: str, role: str) -> pd.DataFrame:
    policy = AccessPolicy.load()
    uploaded = {u["source_id"] for u in list_uploads()}
    grouped: dict[str, dict] = defaultdict(lambda: {"Abschnitte": 0})
    for doc in get_store(index_key).all_docs():
        md = doc.metadata
        sid = md.get("source_id")
        if not sid:
            continue
        roles = md.get("access_roles", [])
        if role not in roles or not policy.allows(role, sid, uploaded=sid in uploaded):
            continue
        row = grouped[sid]
        row.update({"Typ": f"{TYPE_ICONS.get(md.get('source_type'), '')} {TYPE_LABELS.get(md.get('source_type'), '')}",
                    "Titel": md.get("title", ""), "Zugriff": role_badge(roles), "Quelle": sid})
        row["Abschnitte"] += 1
    columns = ["Typ", "Titel", "Zugriff", "Abschnitte", "Quelle"]
    return pd.DataFrame(list(grouped.values()), columns=columns).sort_values(["Typ", "Titel"])


def _render_upload(role: str) -> None:
    st.subheader("Dokument hochladen")
    file = st.file_uploader("PDF, TXT, Markdown, Word oder CSV", type=["pdf", "txt", "md", "docx", "csv"],
                            key="upload")
    if role == "manager":
        roles = st.multiselect("Zugriff für Rollen", list(ROLES), default=list(ROLES),
                               format_func=lambda r: ROLE_LABELS[r], key="upload_roles")
    else:
        roles = list(ROLES)  # a user's upload is always visible to both roles
        st.caption("Hochgeladene Dokumente sind für alle Rollen sichtbar. Nur Manager:innen können den "
                   "Zugriff einschränken.")
    if st.button("Hochladen & indexieren", key="upload_submit", type="primary",
                 disabled=file is None or not roles):
        try:
            item = save_upload(file.name, file.getvalue(), roles, role=role)
        except ValueError as exc:  # German, user-facing validation messages from M3
            st.error(md_escape(exc))
            return
        _run_sync()
        st.success(f"„{md_escape(item.title)}“ wurde hochgeladen und automatisch indexiert.")
        if role == "manager" and item.metadata.get("replaced"):
            st.info("Hinweis: Ein bestehender Upload mit diesem Namen wurde ersetzt.")


def _render_delete(role: str) -> None:
    if role != "manager":
        return
    uploads = _visible_uploads(role)
    if not uploads:
        return
    with st.expander("Hochgeladene Dokumente löschen"):
        name = st.selectbox("Upload", [u["name"] for u in uploads], key="delete_upload")
        if st.button("Löschen", key="delete_submit"):
            try:
                delete_upload(name, role=role)
            except (ValueError, PermissionError) as exc:
                st.error(md_escape(exc))
                return
            _run_sync()
            st.success(f"„{md_escape(name)}“ wurde gelöscht und aus dem Index entfernt.")
            st.rerun()


def render() -> None:
    role = current_role()
    index_key = current_preset().index_key()
    theme.hero("Wissensbasis", "Quellen, Zugriff und Synchronisation",
               "Dokumente, Tabellen, E-Mails und Chats werden rollenbasiert indexiert.",
               chips=[("Rolle", ROLE_LABELS[role]), ("Index", index_key)])
    upload_col, sync_col = st.columns(2, gap="large")

    with upload_col:
        _render_upload(role)

    with sync_col:
        st.subheader("Synchronisation")
        st.caption(f"Automatisch alle {get_settings().sync_interval_s // 60} Minuten; erkennt neue, "
                   "geänderte und gelöschte Dokumente, E-Mails und Chat-Nachrichten.")
        if st.button("🔄 Jetzt synchronisieren", key="sync_now"):
            _run_sync()
        last = _last_index_write(index_key)
        with st.container(key="last_sync"):
            st.caption("Letzte Index-Aktualisierung: " + (f"{last:%d.%m.%Y %H:%M:%S}" if last else "–"))

    _render_reports(role)
    _render_delete(role)

    st.subheader(f"Indexierte Quellen (Index `{md_escape(index_key)}`)")
    with st.container(key="sources_table"):
        table = _sources_table(index_key, role)
        st.caption(f"{len(table)} Quellen · {int(table['Abschnitte'].sum()) if len(table) else 0} Abschnitte")
        st.dataframe(table, hide_index=True, use_container_width=True)
