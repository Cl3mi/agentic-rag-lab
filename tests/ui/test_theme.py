"""Design system: constant CSS, escaped dynamic HTML, stable class names."""
import re

import pytest

from kmu_rag.ui import theme

EVIL = '<script>alert("x")</script>\'"&'


def assert_escaped(html: str) -> None:
    assert "<script" not in html and "alert(\"x\")" not in html
    assert "&lt;script&gt;" in html


def test_css_has_palette_fonts_and_import_with_fallbacks():
    css = theme.THEME_CSS
    for token in ("#FAF7F2", "#FFFFFF", "#14213D", "#5C6B80", "#E3DDD2", "#E85D04", "#0F766E",
                  "#1D4E89", "#7A3E9D", "#C2410C", "#B42318", "#2F7D4F"):
        assert token.lower() in css.lower(), token
    assert "@import url(" in css and "fonts.googleapis.com" in css
    assert "Fraunces" in css and "Georgia" in css and "IBM Plex Sans" in css and "IBM Plex Mono" in css
    assert "ui-monospace" in css and "system-ui" in css  # offline fallbacks
    assert "@media print" in css and "prefers-reduced-motion" in css


def test_css_has_stable_class_names():
    for cls in ("kr-hero", "kr-eyebrow", "kr-chip", "kr-kpis", "kr-kpi", "kr-route", "kr-pill", "kr-section"):
        assert f".{cls}" in theme.THEME_CSS


def test_inject_theme_emits_one_style_block(monkeypatch):
    out = []
    monkeypatch.setattr(theme.st, "html", lambda body, **kw: out.append(body))
    theme.inject_theme()
    assert len(out) == 1 and out[0].startswith("<style>") and out[0].endswith("</style>")
    assert "<script" not in out[0].lower()


def test_hero_escapes_everything():
    html = theme.hero_html(EVIL, EVIL, EVIL, chips=[EVIL, (EVIL, EVIL)])
    assert_escaped(html)
    assert html.count("kr-chip\"") == 2 or html.count("class=\"kr-chip") == 2


def test_hero_without_chips_has_no_chip_row():
    assert "kr-chip" not in theme.hero_html("a", "b", "c")


def test_kpi_row_escapes_and_renders_each_item():
    html = theme.kpi_row_html([(EVIL, EVIL, EVIL), ("Latenz", 1.5, "")])
    assert_escaped(html)
    assert html.count('class="kr-kpi"') == 2 and "1.5" in html


def test_kpi_row_empty():
    assert theme.kpi_row_html([]) == ""


@pytest.mark.parametrize("route", ["internal", "data", "web", "none"])
def test_route_chip_known_routes(route):
    html = theme.route_chip_html(route)
    assert f"kr-route-{route}" in html


def test_route_chip_unknown_route_is_neutral_and_escaped():
    html = theme.route_chip_html(EVIL)
    assert_escaped(html)
    assert "kr-route-none" in html
    assert not re.search(r'class="[^"]*<', html)


def test_status_pill_kind_is_whitelisted_and_text_escaped():
    html = theme.status_pill_html(EVIL, EVIL)
    assert_escaped(html)
    assert "kr-pill-muted" in html
    assert "kr-pill-ok" in theme.status_pill_html("ok", "ok")


def test_section_title_escapes():
    assert_escaped(theme.section_title_html(EVIL))


def test_source_meta_escapes_id_and_whitelists_type():
    html = theme.source_meta_html(EVIL, EVIL)
    assert_escaped(html)
    assert "kr-t-other" in html
    assert "kr-t-internal" in theme.source_meta_html("mail:HR/1", "mail")


def test_renderers_pass_html_to_st_html(monkeypatch):
    out = []
    monkeypatch.setattr(theme.st, "html", lambda body, **kw: out.append(body))
    theme.hero("e", "t", "s")
    theme.kpi_row([("a", "b", "c")])
    theme.route_chip("web")
    theme.status_pill("x", "ok")
    theme.section_title("x")
    theme.source_meta("a", "pdf")
    assert len(out) == 6 and all(isinstance(o, str) and o for o in out)


def test_brand_and_layers_escape():
    assert_escaped(theme.brand_html(EVIL, [(EVIL, EVIL)]))
    assert_escaped(theme.layers_html([(EVIL, [(EVIL, EVIL), (EVIL, "")]), ("b", [("c", "d")])]))


def test_module_never_uses_unsafe_allow_html():
    src = open(theme.__file__, encoding="utf-8").read()
    assert "unsafe_allow_html=True" not in src


def test_no_other_ui_module_uses_unsafe_allow_html_or_st_html():
    import pathlib
    root = pathlib.Path(theme.__file__).parent
    for path in root.rglob("*.py"):
        if path.name == "theme.py":
            continue
        text = path.read_text(encoding="utf-8")
        assert "unsafe_allow_html=True" not in text, path
        assert "st.html(" not in text, path


# ---- render checks: every page renders under AppTest without exceptions ------------------------------
from streamlit.testing.v1 import AppTest  # noqa: E402


def _page_script(module: str) -> str:
    return f"from kmu_rag.ui import theme\ntheme.inject_theme()\nfrom kmu_rag.ui.views import {module}\n{module}.render()\n"


@pytest.mark.parametrize("module", ["architecture", "feedback_view", "knowledge", "chat"])
def test_every_page_renders_without_exception(module, tmp_path, monkeypatch):
    from kmu_rag.settings import get_settings
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    get_settings.cache_clear()
    monkeypatch.setattr("kmu_rag.ui.views.knowledge.get_store", lambda key: type("S", (), {"all_docs": lambda self: []})())
    try:
        at = AppTest.from_string(_page_script(module), default_timeout=30)
        at.run()
        assert not at.exception, at.exception
    finally:
        get_settings.cache_clear()


def test_architecture_page_has_graph_table_and_all_layers():
    at = AppTest.from_string(_page_script("architecture"), default_timeout=30)
    at.run()
    assert not at.exception
    assert len(at.get("graphviz_chart")) == 1
    from kmu_rag.ui.views import architecture
    assert len(architecture.LAYERS) == 6 and "Agent" in " ".join(m.value for m in at.markdown)


# ---- guided tour builders ----------------------------------------------------------------------------------------
def test_tour_builders_escape_and_whitelist():
    assert_escaped(theme.tour_head_html(EVIL, EVIL, EVIL))
    assert_escaped(theme.tour_goal_html(EVIL, [EVIL, EVIL]))
    assert_escaped(theme.tour_caption_label_html(EVIL))
    rail = theme.progress_rail_html(2, 5, [0, 1])
    assert rail.count("kr-rail-seg") == 5 and rail.count("kr-rail-done") == 2 and rail.count("kr-rail-current") == 1
    assert "kr-rail-todo" in rail


def test_tour_css_is_constant_and_has_selectors():
    for sel in (".st-key-tour_banner", ".st-key-tour_status", ".kr-rail-current", ".kr-tour-list"):
        assert sel in theme.THEME_CSS
    assert "stSidebar" in theme.FOCUS_CSS and "stToolbar" in theme.FOCUS_CSS
    assert theme.THEME_CSS.count("<style>") == 1 and theme.THEME_CSS.endswith("</style>")
    assert theme.focus_css_html().startswith("<style>") and "<script" not in theme.focus_css_html().lower()


def test_tour_renderers_use_st_html(monkeypatch):
    out = []
    monkeypatch.setattr(theme.st, "html", lambda body, **kw: out.append(body))
    theme.tour_head("a", "b", "c")
    theme.progress_rail(0, 3)
    theme.tour_goal("g", ["x"])
    theme.tour_caption_label("l")
    theme.focus_mode()
    assert len(out) == 5 and all(out)


def test_inject_theme_emits_on_every_run_not_once_per_session(monkeypatch):
    """Regression: a per-session guard dropped the stylesheet after the first rerun (Streamlit removes
    elements that a run does not emit again), so only the very first page load was styled."""
    out = []
    monkeypatch.setattr(theme.st, "html", lambda body, **kw: out.append(body))
    for _ in range(3):  # three script runs of the same session
        theme.inject_theme()
    assert len(out) == 3 and all(b == theme.THEME_CSS for b in out)


def test_tour_secondary_buttons_are_light_on_navy_including_text_descendants():
    css = theme.THEME_CSS
    for key in ("tour_prev", "tour_stop", "tour_rerun", "tour_next"):
        assert f".st-key-{key} button" in css
    assert ".st-key-tour_prev button *" in css
    assert "rgba(250,247,242,.35)" in css and "#FAF7F2" in css
    assert 'stBaseButton-primary' in css and ":disabled" in css
    # focus toggle: light label, orange track when checked, light thumb
    assert ".st-key-tour_focus" in css and ":has(input:checked)" in css
    # no more white fill for banner buttons
    assert "background:#fff;color:var(--kr-ink)" not in css


def test_sidebar_disabled_buttons_stay_readable():
    assert '[data-testid="stSidebar"] button:disabled{opacity:.55' in theme.THEME_CSS


def test_focus_css_hides_chrome_and_uses_full_width():
    for sel in ("stSidebar", "stSidebarCollapsedControl", "stToolbar", "stHeader", "stDecoration", "stStatusWidget"):
        assert f'[data-testid="{sel}"]' in theme.FOCUS_CSS
    assert '[data-testid="stMainBlockContainer"]' in theme.FOCUS_CSS
    assert "max-width:none" in theme.FOCUS_CSS and "padding:2rem 3rem" in theme.FOCUS_CSS


def test_layers_can_be_compact_and_wrap():
    assert "kr-layers-rail" in theme.layers_html([("a", [("b", "c")])], compact=True)
    assert "kr-layers-rail" not in theme.layers_html([("a", [("b", "c")])])
    assert "overflow-wrap:anywhere" in theme.THEME_CSS and "minmax(0,1fr)" in theme.THEME_CSS


def test_fact_grid_escapes_and_keeps_label_value_text():
    html = theme.fact_grid_html([("Modell", "qwen2.5:7b"), (EVIL, EVIL)])
    assert_escaped(html)
    assert "Modell:" in html and "qwen2.5:7b" in html
    assert html.count('class="kr-fact"') == 2
    assert "\n" in html  # cells separated by newlines so text_content() keeps "Preset: x" parseable


def test_fact_grid_empty_and_css():
    assert theme.fact_grid_html([]) == ""
    for cls in (".kr-facts", ".kr-fact"):
        assert cls in theme.THEME_CSS
    assert "auto-fit" in theme.THEME_CSS


def test_answer_blocks_have_no_hardcoded_width_in_focus_mode():
    css = theme.THEME_CSS
    assert 'st-key-answer_' in css and "min-width:0" in css
    assert "max-width:none" in theme.FOCUS_CSS


def test_no_stylesheet_contains_markup_like_text():
    """Regression: a CSS comment with '<div ...>' made DOMPurify (st.html) drop the whole <style> element, so the
    entire design vanished after the first rerun. Stylesheet bodies must not contain '<' or '>' inside comments/text."""
    import re

    sheets = {"THEME_CSS": theme.THEME_CSS}
    focus = getattr(theme, "FOCUS_CSS", "")
    if focus:
        sheets["FOCUS_CSS"] = focus
    for name, css in sheets.items():
        body = css.replace("<style>", "", 1).rsplit("</style>", 1)[0]
        assert "<" not in body, f"{name}: markup-like '<' in stylesheet at {body.index('<')}: {body[body.index('<')-40:body.index('<')+40]!r}"
        for comment in re.findall(r"/\*.*?\*/", body, flags=re.S):
            assert ">" not in comment, f"{name}: '>' inside a CSS comment: {comment[:80]!r}"
