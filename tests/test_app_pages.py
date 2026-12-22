"""End-to-end Streamlit AppTest verifying all 20 public pages, Light & Dark themes,
global filters (City, Week, Hour Band, Experiment Group, Reset), and private route.
"""

from __future__ import annotations

from pathlib import Path
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def _goto_page(at: AppTest, section: str, page_name: str) -> None:
    if at.sidebar.radio(key="nav_section").value != section:
        at.sidebar.radio(key="nav_section").set_value(section).run()
    at.radio(key="nav_page_pill").set_value(page_name).run()


def test_all_20_public_pages_filters_and_themes():
    at = AppTest.from_file(APP_PATH, default_timeout=45)
    at.run()
    assert not at.exception, f"Initial Light Mode render failed: {at.exception}"

    sections = at.sidebar.radio(key="nav_section").options
    assert len(sections) == 5

    visited_pages: list[str] = []
    for sec in sections:
        at.sidebar.radio(key="nav_section").set_value(sec).run()
        assert not at.exception, f"Section '{sec}' raised exception: {at.exception}"
        for page_name in list(at.radio(key="nav_page_pill").options):
            at.radio(key="nav_page_pill").set_value(page_name).run()
            assert not at.exception, f"Page '{page_name}' raised exception: {at.exception}"
            visited_pages.append(page_name)

    assert len(visited_pages) == 20

    # Verify BI Learning Mode toggle + concept switching
    at.sidebar.toggle(key="learning_toggle").set_value(True).run()
    assert not at.exception
    at.selectbox(key="learning_concept_sel").set_value("Statistical Significance").run()
    assert not at.exception

    # Verify Executive Command Centre Show Results, Explain Results, & Jump to Simulator
    _goto_page(at, "Overview & P&L", "1. Executive Command Centre")
    at.button(key="exec_show_results").click().run()
    assert not at.exception
    assert at.session_state["exec_result"]["run_number"] == 1
    at.button(key="exec_quick_explain").click().run()
    assert not at.exception
    assert at.session_state["exec_explain_open"] is True
    at.button(key="exp_btn_k4").click().run()
    assert not at.exception
    at.button(key="exec_open_sim").click().run()
    assert not at.exception
    assert at.sidebar.radio(key="nav_section").value == "Decision & AI"
    assert at.radio(key="nav_page_pill").value == "9. Business Scenario Simulator"

    # Verify Dark Mode toggle + rendering on complex chart/filter pages
    at.sidebar.toggle(key="theme_toggle").set_value(True).run()
    assert not at.exception
    for sec, p in [
        ("Overview & P&L", "1. Executive Command Centre"),
        ("Overview & P&L", "5. Store & Night Operations Heatmap"),
        ("Growth & Forecast", "8. Four-Week Night Demand Forecast"),
        ("Decision & AI", "10. CFO Decision Centre"),
    ]:
        _goto_page(at, sec, p)
        assert not at.exception, f"Dark Mode page '{p}' raised exception: {at.exception}"

    # Test global filters (City + Week + Hour Band + Experiment Group) + Reset
    at.sidebar.multiselect(key="gf_cities").set_value(["Hyderabad"]).run()
    at.sidebar.multiselect(key="gf_weeks").set_value([9, 10]).run()
    at.sidebar.selectbox(key="gf_hour_band").set_value("00:00–01:59 (Early Night)").run()
    at.sidebar.selectbox(key="gf_exp_grp").set_value("control").run()
    assert not at.exception

    at.sidebar.button(key="gf_reset").click().run()
    assert not at.exception
    assert len(at.sidebar.multiselect(key="gf_cities").value) == 4
    assert at.sidebar.selectbox(key="gf_hour_band").value == "All"


def test_private_interview_prep_page_route():
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.query_params["dev"] = "interview"
    at.run()
    assert not at.exception
