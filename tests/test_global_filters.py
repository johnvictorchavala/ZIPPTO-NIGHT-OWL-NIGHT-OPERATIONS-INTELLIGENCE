"""Tests covering all 10 global filter UX, state accuracy, diagnostics, and smart empty-state scenarios."""

from __future__ import annotations

from pathlib import Path
from streamlit.testing.v1 import AppTest

from src.metrics import GlobalFilter, compute_filter_diagnostics, get_filtered_night_day_metrics

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def test_filter_diagnostics_counts_and_empty_recovery():
    # Default scope matches all 173,726 post-launch delivered orders
    diag_def = compute_filter_diagnostics(GlobalFilter())
    assert diag_def["final_count"] == 173726
    assert diag_def["first_zero_stage"] is None

    # Day-only store (SBEN04) + Night only -> 0 matching records, with real recovery counts!
    gf_empty = GlobalFilter(
        cities=("Bengaluru",),
        date_start="2026-09-28",
        date_end="2026-11-22",
        hour_band="Night (00:00–04:00 IST)",
        stores=("SBEN04",),
    )
    diag_empty = compute_filter_diagnostics(gf_empty)
    assert diag_empty["final_count"] == 0
    assert diag_empty["first_zero_stage"] == "After Store Filter"
    assert diag_empty["leave_one_out_recovery"]["stores"] == 10070  # Bengaluru night orders
    assert diag_empty["leave_one_out_recovery"]["hour_band"] > 0    # SBEN04 daytime orders


def test_all_10_global_filter_ui_scenarios():
    at = AppTest.from_file(APP_PATH, default_timeout=45)
    at.run()
    assert not at.exception

    # 1. Default intelligent filters
    assert set(at.sidebar.multiselect(key="gf_cities").value) == {"Bengaluru", "Gurugram", "Hyderabad", "Mumbai"}
    assert at.sidebar.selectbox(key="gf_hour_band").value == "All"
    assert at.sidebar.selectbox(key="gf_exp_grp").value == "All"
    assert at.sidebar.multiselect(key="gf_stores").value == []
    assert at.sidebar.selectbox(key="gf_cust_seg").value == "All"
    assert at.sidebar.multiselect(key="gf_weeks").value == []

    # Helper to read markdown chip text
    def all_md() -> str:
        return "\n".join(str(m.value) for m in at.markdown)

    assert "All 4 cities" in all_md()

    # 2. Selecting one city -> summary must NOT say "All 4"
    at.sidebar.multiselect(key="gf_cities").set_value(["Hyderabad"]).run()
    assert not at.exception
    assert "1 selected (Hyderabad)" in all_md()
    assert "All 4 cities" not in all_md()

    # 3. Selecting all four cities
    at.sidebar.multiselect(key="gf_cities").set_value(["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]).run()
    assert not at.exception
    assert "All 4 cities" in all_md()

    # 4. Selecting one store (SBEN00)
    at.sidebar.multiselect(key="gf_stores").set_value(["SBEN00"]).run()
    assert not at.exception
    assert "1 selected (SBEN00)" in all_md()

    # 5. Selecting Night only
    at.sidebar.selectbox(key="gf_hour_band").set_value("Night (00:00–04:00 IST)").run()
    assert not at.exception
    assert "Night only (00:00–04:00 IST)" in all_md()

    # 6. Selecting customer segment
    at.sidebar.selectbox(key="gf_cust_seg").set_value("Repeat (2+ Night Orders)").run()
    assert not at.exception
    assert "Repeat (2+ Night Orders)" in all_md()

    # 7. Combining multiple filters + Show Filter Diagnostics ON
    at.sidebar.multiselect(key="gf_weeks").set_value([9, 10]).run()
    at.sidebar.toggle(key="show_filter_diagnostics").set_value(True).run()
    assert not at.exception

    # 8. Producing an empty result (day-only store SBEN04 + Night only)
    at.sidebar.multiselect(key="gf_stores").set_value(["SBEN04"]).run()
    assert not at.exception
    assert "No matching executive order records found" in all_md()

    # 9. Clearing ONLY ONE filter (Store) preserves Night only & Weeks!
    at.button(key="empty_clr_stores_executive order records").click().run()
    assert not at.exception
    assert at.sidebar.multiselect(key="gf_stores").value == []
    assert at.sidebar.selectbox(key="gf_hour_band").value == "Night (00:00–04:00 IST)"
    assert at.sidebar.multiselect(key="gf_weeks").value == [9, 10]

    # 10. Resetting all filters restores full defaults
    at.sidebar.button(key="gf_reset").click().run()
    assert not at.exception
    assert len(at.sidebar.multiselect(key="gf_cities").value) == 4
    assert at.sidebar.selectbox(key="gf_hour_band").value == "All"
    assert at.sidebar.multiselect(key="gf_stores").value == []
    assert at.sidebar.selectbox(key="gf_cust_seg").value == "All"
    assert at.sidebar.multiselect(key="gf_weeks").value == []
    assert "All 4 cities" in all_md()
