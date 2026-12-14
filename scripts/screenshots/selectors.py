"""Every UI label/locator the screenshot script relies on — change them here only.

Streamlit locators use the keyed containers (``st.container(key=...)`` renders as ``.st-key-<key>``), the
same selectors that ``scripts/verify_ui.py`` verified live in M6 (68 PASS). Text locators are only used for
Phoenix, Mattermost and Roundcube. ``*_label`` entries are German UI strings that must appear verbatim in
``app/kmu_rag/ui`` (checked by tests/scripts/test_selectors.py).
"""

SELECTORS: dict[str, str] = {
    # Streamlit app: layout and pages
    "sidebar": '[data-testid="stSidebar"]',
    "nav_link": '[data-testid="stSidebarNav"] a',
    "nav_chat": "chat",
    "nav_knowledge": "wissensbasis",
    "nav_feedback": "feedback",
    # role / expert mode (widget keys)
    "role_group": ".st-key-role",
    "role_manager": "Manager:in",
    "role_user": "Mitarbeiter:in",
    "sidebar_role_label": "Rolle",
    "expert_toggle": ".st-key-expert_mode",
    "expert_label": "Expertenmodus",
    "preset_select": ".st-key-preset",
    "clear_chat": ".st-key-clear_chat button",
    # chat
    "chat_input": '[data-testid="stChatInput"] textarea',
    "answer": '[class*="st-key-answer_"]',
    "status_running": '[data-testid="stStatusWidget"]',
    "sources_expander": '[class*="st-key-sources_"]',
    "trace_expander": '[class*="st-key-steps_"] details summary',
    "feedback_up": '[class*="st-key-fb_up_"] button',
    "feedback_comment": '[class*="st-key-fb_comment_"] input',
    # knowledge page
    "file_input": 'input[type="file"]',
    "upload_roles": ".st-key-upload_roles",
    "upload_submit": ".st-key-upload_submit button",
    "upload_label": "Dokument hochladen",
    "upload_submit_label": "Hochladen & indexieren",
    "sync_now": ".st-key-sync_now button",
    "sync_label": "Jetzt synchronisieren",
    "sync_report": ".st-key-sync_report",
    "sources_table": ".st-key-sources_table",
    # feedback page
    "feedback_stats": ".st-key-feedback_stats",
    # Phoenix
    "phoenix_project": "kmu-rag",
    # Mattermost (public channel from seed/fixtures/chat/vertrieb.json)
    "mm_login_user_placeholder": "Email or Username",
    "mm_login_password_placeholder": "Password",
    "mm_login_button": "Log in",
    "mm_channel": "vertrieb",
    # Roundcube
    "rc_user": 'input[name="_user"]',
    "rc_pass": 'input[name="_pass"]',
    "rc_submit": "#rcmloginsubmit",
    "rc_first_message": "#messagelist tbody tr",
}
