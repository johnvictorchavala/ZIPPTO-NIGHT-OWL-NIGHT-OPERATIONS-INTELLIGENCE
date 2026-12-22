"""Automated tests for Show Results calculations, dynamic explanations, validation,
PDF export, driver bridge reconciliation, and the full Final Acceptance Test UI journey.
"""

from __future__ import annotations

import math
from pathlib import Path
from streamlit.testing.v1 import AppTest

from src.scenario_engine import (
    ScenarioParams,
    build_scenario_comparison_df,
    build_scenario_pdf_bytes,
    generate_dynamic_result_explanation,
    run_scenario_calculation,
)

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def _goto_page(at: AppTest, section: str, page_name: str) -> None:
    if at.sidebar.radio(key="nav_section").value != section:
        at.sidebar.radio(key="nav_section").set_value(section).run()
    at.radio(key="nav_page_pill").set_value(page_name).run()


def test_exact_baseline_matches_official_q6_and_bridge_reconciles():
    # Official Night baseline (no hypothetical overrides)
    base_params = ScenarioParams(
        cities=("Bengaluru", "Mumbai", "Gurugram", "Hyderabad"),
        date_start="2026-09-28",
        date_end="2026-11-22",
        operating_hours="Night (00:00–04:00 IST)",
        is_hypothetical_mode=False,
    )
    res_base = run_scenario_calculation(base_params)
    assert res_base["ok"] and not res_base["empty"]
    assert res_base["baseline"]["orders"] == 29343
    assert math.isclose(res_base["baseline"]["store_cost"], 2060800.0, abs_tol=0.01)
    assert math.isclose(res_base["baseline"]["cm_per_order"], -24.36, abs_tol=0.01)
    assert math.isclose(res_base["delta_cm"], 0.0, abs_tol=0.05)

    # Hypothetical scenario: Fee 30, Rider 48, Pack 6.5, 2 stores/city, +10% AOV, -10% vol
    hypo_params = ScenarioParams(
        cities=("Bengaluru", "Mumbai"),
        date_start="2026-09-28",
        date_end="2026-11-22",
        operating_hours="Night (00:00–04:00 IST)",
        delivery_fee_inr=30.0,
        rider_cost_inr=48.0,
        packaging_cost_inr=6.5,
        store_cost_per_night_inr=2000.0,
        night_stores_per_city=2,
        aov_change_pct=10.0,
        demand_change_pct=-10.0,
        is_hypothetical_mode=True,
    )
    res_h = run_scenario_calculation(hypo_params)
    assert res_h["ok"] and not res_h["empty"]
    bridge_sum = sum(d["impact_inr"] for d in res_h["driver_bridge"])
    assert math.isclose(bridge_sum, res_h["delta_cm"], abs_tol=0.5), f"Bridge {bridge_sum} != delta {res_h['delta_cm']}"

    # Dynamic explanation reflects profitable scenario
    exp = generate_dynamic_result_explanation(res_h)
    assert "Profitable" in exp["headline"]
    assert len(exp["next_actions"]) >= 1

    # Comparison DF & PDF bytes
    comp_df = build_scenario_comparison_df(res_h)
    assert len(comp_df) >= 10
    pdf = build_scenario_pdf_bytes(res_h, exp)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


def test_validation_errors_and_empty_results():
    bad = ScenarioParams(
        cities=(),
        date_start="2026-11-20",
        date_end="2026-10-01",
        rider_cost_inr=-10.0,
    )
    res_bad = run_scenario_calculation(bad)
    assert not res_bad["ok"]
    assert len(res_bad["errors"]) == 3

    # Non-overlapping date & week -> empty slice handled cleanly
    empty_p = ScenarioParams(
        cities=("Hyderabad",),
        date_start="2026-11-20",
        date_end="2026-11-22",
        weeks=(9,),
        operating_hours="Night (00:00–04:00 IST)",
    )
    res_empty = run_scenario_calculation(empty_p)
    assert res_empty["ok"] and res_empty["empty"]


def test_final_acceptance_journey_simulator():
    at = AppTest.from_file(APP_PATH, default_timeout=45)
    at.run()
    assert not at.exception

    # 1. Open Business Scenario Simulator
    _goto_page(at, "Decision & AI", "9. Business Scenario Simulator")
    assert not at.exception
    assert "sim_result" not in at.session_state

    # 2–4. Select Hyderabad, Early Night, modify rider & store costs
    at.multiselect(key="sim_cities").set_value(["Hyderabad"]).run()
    at.selectbox(key="sim_hrs").set_value("Early Night (00:00–01:59 IST)").run()
    at.slider(key="sim_rider").set_value(48.0).run()
    at.slider(key="sim_scost").set_value(1800.0).run()

    # 5–6. Click Show Results & verify Run #1 appears
    at.button(key="sim_show_results").click().run()
    assert not at.exception
    r1 = at.session_state["sim_result"]
    assert r1["run_number"] == 1
    assert r1["params"].cities == ("Hyderabad",)
    assert r1["params"].operating_hours == "Early Night (00:00–01:59 IST)"
    assert r1["projected"]["avg_rider_cost"] == 48.0

    # 7–8. Click Explain Results & verify explanation opens
    at.button(key="sim_explain_btn").click().run()
    assert not at.exception
    assert at.session_state["sim_explain_open"] is True

    # Save Run #1 to Compare
    at.button(key="sim_save_btn").click().run()
    assert not at.exception
    assert len(at.session_state["sim_saved_scenarios"]) == 1

    # 9. Change preferences (without clicking Show Results yet) -> stale signature differs
    at.multiselect(key="sim_cities").set_value(["Bengaluru"]).run()
    at.selectbox(key="sim_hrs").set_value("Night (00:00–04:00 IST)").run()
    at.slider(key="sim_fee").set_value(30.0).run()
    at.slider(key="sim_rider").set_value(50.0).run()
    old_sig = r1["signature"]

    # 10–11. Click Show Results again -> previous results replaced with Run #2 Bengaluru
    at.button(key="sim_show_results").click().run()
    assert not at.exception
    r2 = at.session_state["sim_result"]
    assert r2["run_number"] == 2
    assert r2["signature"] != old_sig
    assert r2["params"].cities == ("Bengaluru",)
    assert r2["baseline"]["orders"] == 10070
    assert r2["projected"]["avg_delivery_fee"] == 30.0
    assert at.session_state["sim_explain_open"] is False

    # Test Reset Scenario
    at.button(key="sim_reset_btn").click().run()
    assert not at.exception
    assert "sim_result" not in at.session_state


def test_show_results_on_night_day_city_and_cfo_decision():
    at = AppTest.from_file(APP_PATH, default_timeout=45)
    at.run()

    # Page 2: Night vs Day Show Results + Explain Results
    _goto_page(at, "Overview & P&L", "2. Night vs Day Analysis")
    at.selectbox(key="nd_focus_hrs").set_value("Late Night (02:00–03:59 IST)").run()
    at.button(key="nd_show_results").click().run()
    assert not at.exception
    assert at.session_state["nd_result"]["run_number"] == 1
    at.button(key="nd_explain_btn").click().run()
    assert not at.exception
    assert at.session_state["nd_explain_open"] is True

    # Page 3: City Performance Show Results + Explain Results
    _goto_page(at, "Overview & P&L", "3. City Performance")
    at.multiselect(key="cp_sel_cities").set_value(["Gurugram", "Hyderabad"]).run()
    at.button(key="cp_show_results").click().run()
    assert not at.exception
    assert at.session_state["cp_result"]["baseline"]["orders"] == 5239 + 5061
    at.button(key="cp_explain_btn").click().run()
    assert not at.exception
    assert at.session_state["cp_explain_open"] is True

    # Page 10: CFO Decision Centre Show Results + Explain Results
    _goto_page(at, "Decision & AI", "10. CFO Decision Centre")
    at.number_input(key="dec_cm_sev").set_value(-40.0).run()
    at.button(key="dec_show_results").click().run()
    assert not at.exception
    assert at.session_state["dec_applied_thresholds"][0] == -40.0
    at.button(key="dec_explain_btn").click().run()
    assert not at.exception
    assert at.session_state["dec_explain_open"] is True
