"""Comprehensive consistency & filter-separation audit tests.

Verifies exact SQL parity between src/metrics.py and src/scenario_engine.py across:
All Hours, Night-only, Day-only, custom date ranges, multi-week selections, city filters,
store filters, experiment group filters, customer segment passthrough, baseline-vs-filtered
diffs, 8-field metric explanations, and UI filter separation banners.
"""

from __future__ import annotations

import math
from pathlib import Path
from streamlit.testing.v1 import AppTest

from src.metrics import GlobalFilter, get_filtered_night_day_metrics
from src.scenario_engine import (
    ScenarioParams,
    build_eight_metric_explanations,
    build_official_vs_filtered_diff,
    get_official_baseline_for_hours,
    run_scenario_calculation,
)

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")
ALL_CITIES = ("Bengaluru", "Gurugram", "Hyderabad", "Mumbai")


def _check_parity(gf: GlobalFilter, operating_hours: str) -> dict:
    nd = get_filtered_night_day_metrics(gf)
    sp = ScenarioParams(
        cities=gf.cities,
        date_start=gf.date_start or "2026-09-28",
        date_end=gf.date_end or "2026-11-22",
        weeks=gf.weeks,
        operating_hours=operating_hours,
        experiment_group=gf.experiment_group,
        stores=gf.stores,
        customer_segment=gf.customer_segment,
        is_hypothetical_mode=False,
    )
    res = run_scenario_calculation(sp)
    assert res["ok"] and not res["empty"], f"Unexpected failure for {gf} / {operating_hours}"
    b = res["baseline"]

    exp_orders = int(nd["orders"].sum())
    exp_net_gmv = float(nd["net_gmv"].sum())
    exp_net_rev = float(nd["net_revenue"].sum())
    exp_cm = float(nd["contribution_margin"].sum())
    assert b["orders"] == exp_orders, f"Orders mismatch: {b['orders']} vs {exp_orders}"
    assert math.isclose(b["net_gmv"], exp_net_gmv, abs_tol=0.02)
    assert math.isclose(b["net_revenue"], exp_net_rev, abs_tol=0.02)
    assert math.isclose(b["contribution_margin"], exp_cm, abs_tol=0.05)
    return res


def test_all_8_filter_modes_match_sql_and_metrics():
    # 1. All Hours comparison
    r_all = _check_parity(GlobalFilter(cities=ALL_CITIES, hour_band="All"), "All Operating Hours (00:00–23:59 IST)")
    assert r_all["baseline"]["orders"] == 173726
    assert r_all["baseline"]["repeat_metric_label"] == "Active-Window Repeat Rate"

    # 2. Night-only analysis
    r_night = _check_parity(GlobalFilter(cities=ALL_CITIES, hour_band="Night (00:00–04:00 IST)"), "Night (00:00–04:00 IST)")
    assert r_night["baseline"]["orders"] == 29343
    assert math.isclose(r_night["baseline"]["cm_per_order"], -24.36, abs_tol=0.01)
    assert r_night["baseline"]["repeat_metric_label"] == "Night Repeat Rate"
    assert not r_night["baseline"]["fixed_store_cost_is_unallocated"]

    # 3. Day-only analysis
    r_day = _check_parity(GlobalFilter(cities=ALL_CITIES, hour_band="Day (06:00–23:59 IST)"), "Day (06:00–23:59 IST)")
    assert r_day["baseline"]["orders"] == 144383
    assert math.isclose(r_day["baseline"]["cm_per_order"], 94.88, abs_tol=0.01)
    assert r_day["baseline"]["repeat_metric_label"] == "Day Repeat Rate"

    # 4. Custom date range + Official vs Filtered diff
    r_dates = _check_parity(
        GlobalFilter(cities=ALL_CITIES, date_start="2026-10-01", date_end="2026-10-31", hour_band="Night (00:00–04:00 IST)"),
        "Night (00:00–04:00 IST)",
    )
    off = get_official_baseline_for_hours("Night (00:00–04:00 IST)")
    diff_df, reasons, differs = build_official_vs_filtered_diff(r_dates, off)
    assert differs is True
    assert len(reasons) >= 1 and "2026-10-01" in reasons[0]
    assert len(diff_df) == 10

    # 5. Multiple week selections
    _check_parity(
        GlobalFilter(cities=ALL_CITIES, weeks=(9, 12, 15), hour_band="Night (00:00–04:00 IST)"),
        "Night (00:00–04:00 IST)",
    )

    # 6. City filters
    _check_parity(
        GlobalFilter(cities=("Bengaluru", "Hyderabad"), hour_band="Night (00:00–04:00 IST)"),
        "Night (00:00–04:00 IST)",
    )

    # 7. Store filters
    _check_parity(
        GlobalFilter(cities=("Bengaluru", "Hyderabad"), stores=("SBEN00", "SHYD00"), hour_band="Night (00:00–04:00 IST)"),
        "Night (00:00–04:00 IST)",
    )

    # 8. Experiment group filters -> fixed store cost MUST be flagged unallocated!
    for arm in ("free_delivery", "control"):
        r_arm = _check_parity(
            GlobalFilter(cities=ALL_CITIES, experiment_group=arm, hour_band="Night (00:00–04:00 IST)"),
            "Night (00:00–04:00 IST)",
        )
        assert r_arm["baseline"]["fixed_store_cost_is_unallocated"] is True

    # 9. Customer segment passthrough MUST match metrics.py identically!
    r_cust = _check_parity(
        GlobalFilter(cities=ALL_CITIES, customer_segment="Repeat (2+ Night Orders)", hour_band="Night (00:00–04:00 IST)"),
        "Night (00:00–04:00 IST)",
    )
    assert r_cust["baseline"]["fixed_store_cost_is_unallocated"] is True


def test_eight_metric_explanations_complete():
    r = run_scenario_calculation(
        ScenarioParams(
            cities=ALL_CITIES,
            date_start="2026-09-28",
            date_end="2026-11-22",
            operating_hours="Night (00:00–04:00 IST)",
            is_hypothetical_mode=False,
        )
    )
    eight = build_eight_metric_explanations(r)
    assert len(eight) == 8
    required_fields = {
        "actual_value",
        "definition",
        "formula",
        "selected_filters",
        "source_data",
        "calculation_breakdown",
        "business_interpretation",
        "management_action",
    }
    for m_name, payload in eight.items():
        assert set(payload.keys()) == required_fields, f"{m_name} missing fields"
        for k, v in payload.items():
            assert str(v).strip(), f"{m_name}.{k} is empty"


def test_ui_filter_separation_and_night_day_integrity():
    at = AppTest.from_file(APP_PATH, default_timeout=45)
    at.run()
    assert not at.exception

    def all_md() -> str:
        return "\n".join(str(m.value) for m in at.markdown)

    # Set global sidebar filter to Night-only + Hyderabad
    at.sidebar.multiselect(key="gf_cities").set_value(["Hyderabad"]).run()
    at.sidebar.selectbox(key="gf_hour_band").set_value("Night (00:00–04:00 IST)").run()
    assert not at.exception
    # Page 1 should show Official Baseline vs Active Filtered Slice callout
    assert "Active Filtered Slice vs Official Post-Launch Baseline" in all_md()

    # Page 2 (Night vs Day Analysis) MUST STILL show BOTH Night and Day + Scope Note!
    at.radio(key="nav_page_pill").set_value("2. Night vs Day Analysis").run()
    assert not at.exception
    assert "Comparing Both Night & Day Windows" in all_md()
    # Custom Show Results inherits Customer/Cities/Dates cleanly & flags override
    at.selectbox(key="nd_focus_exp").set_value("control").run()
    assert "Custom Analysis Uses Different Filters Than Global Sidebar" in all_md()
    at.button(key="nd_show_results").click().run()
    assert not at.exception
    assert "Fixed Night Store Cost Scope Notice" in all_md()

    # Page 9 (Simulator): Sync from Global Filters copies Hyderabad & Night-only!
    at.sidebar.radio(key="nav_section").set_value("Decision & AI").run()
    at.radio(key="nav_page_pill").set_value("9. Business Scenario Simulator").run()
    assert not at.exception
    assert "Simulator Uses Independent Scope Controls" in all_md()
    at.button(key="sim_sync_global_btn").click().run()
    assert not at.exception
    assert at.multiselect(key="sim_cities").value == ["Hyderabad"]
    assert at.selectbox(key="sim_hrs").value == "Night (00:00–04:00 IST)"
