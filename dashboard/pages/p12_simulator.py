"""Page 9: Business Scenario Simulator — Interactive Show Results & Explain Workflow."""

from __future__ import annotations

import datetime
import streamlit as st

from dashboard.components.results_panel import render_scenario_results_panel, scroll_to_anchor
from dashboard.components.widgets import note_panel, section_heading
from src.metrics import GlobalFilter
from src.scenario_engine import OPERATING_HOURS_OPTIONS, ScenarioParams, run_scenario_calculation

ALL_CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
DEFAULT_START = datetime.date(2026, 9, 28)
DEFAULT_END = datetime.date(2026, 11, 22)


def _sync_sim_from_global(gf: GlobalFilter) -> None:
    """Explicitly copy active global sidebar filters into Simulator Step 1."""
    if gf.cities:
        st.session_state["sim_cities"] = list(gf.cities)
    d1 = datetime.date.fromisoformat(gf.date_start) if gf.date_start else DEFAULT_START
    d2 = datetime.date.fromisoformat(gf.date_end) if gf.date_end else DEFAULT_END
    st.session_state["sim_dates"] = (max(DEFAULT_START, d1), min(DEFAULT_END, d2))
    st.session_state["sim_weeks"] = list(gf.weeks)
    hb_map = {
        "Night (00:00–04:00 IST)": OPERATING_HOURS_OPTIONS[0],
        "00:00–01:59 (Early Night)": OPERATING_HOURS_OPTIONS[1],
        "02:00–03:59 (Late Night)": OPERATING_HOURS_OPTIONS[2],
        "Day (06:00–23:59 IST)": OPERATING_HOURS_OPTIONS[3],
        "All": OPERATING_HOURS_OPTIONS[4],
    }
    st.session_state["sim_hrs"] = hb_map.get(gf.hour_band, OPERATING_HOURS_OPTIONS[0])
    st.session_state["sim_exp_grp"] = gf.experiment_group


def _reset_sim_state() -> None:
    st.session_state["sim_cities"] = ["Bengaluru", "Mumbai"]
    st.session_state["sim_dates"] = (DEFAULT_START, DEFAULT_END)
    st.session_state["sim_weeks"] = []
    st.session_state["sim_hrs"] = OPERATING_HOURS_OPTIONS[0]
    st.session_state["sim_exp_grp"] = "All"
    st.session_state["sim_spc"] = 2
    st.session_state["sim_scost"] = 2300.0
    st.session_state["sim_fee"] = 25.0
    st.session_state["sim_rider"] = 58.0
    st.session_state["sim_pack"] = 7.0
    st.session_state["sim_mov"] = 499.0
    st.session_state["sim_aov"] = 10.0
    st.session_state["sim_vol"] = 0.0
    st.session_state.pop("sim_result", None)
    st.session_state["sim_explain_open"] = False
    st.session_state["sim_error_msgs"] = []


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Business Scenario Simulator (Hypothetical Planning Model)")
    st.markdown(
        '<div class="hypo-banner">HYPOTHETICAL SIMULATION ONLY — Select your preferences below and click <strong>Show Results</strong> to compute fresh projections against the real Zippto baseline. Historical actuals are always kept separate.</div>',
        unsafe_allow_html=True,
    )
    sync_c1, sync_c2 = st.columns([3.8, 1.4])
    with sync_c1:
        note_panel(
            "Filter Separation: Simulator Uses Independent Scope Controls",
            "Step 1 controls below are intentionally decoupled from the Global Sidebar filters so your planning scenarios are not silently overwritten. "
            f"Sidebar currently has: <strong>{len(gf.cities)}/4 cities</strong> | <strong>{gf.date_start or '2026-09-28'} to {gf.date_end or '2026-11-22'}</strong> | <strong>{gf.hour_band}</strong> | <strong>Exp: {gf.experiment_group}</strong>.",
            tone="accent",
        )
    with sync_c2:
        st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
        st.button("Sync from Global Filters", key="sim_sync_global_btn", on_click=_sync_sim_from_global, args=(gf,), width="stretch")

    if "sim_run_counter" not in st.session_state:
        st.session_state["sim_run_counter"] = 0
    if "sim_saved_scenarios" not in st.session_state:
        st.session_state["sim_saved_scenarios"] = []
    if "sim_error_msgs" not in st.session_state:
        st.session_state["sim_error_msgs"] = []

    # Step 1: Slice Selection (Cities, Date Range, Week, Operating Hours, Experiment Group)
    st.markdown("**Step 1: Select Scope & Historical Baseline Slice**")
    s1, s2, s3, s4 = st.columns([2, 1.8, 1.6, 1.4])
    with s1:
        sel_cities = st.multiselect(
            "Cities",
            options=ALL_CITIES,
            default=st.session_state.get("sim_cities", ["Bengaluru", "Mumbai"]),
            key="sim_cities",
        )
    with s2:
        sel_dates = st.date_input(
            "Date Range (Since Launch)",
            value=st.session_state.get("sim_dates", (DEFAULT_START, DEFAULT_END)),
            min_value=DEFAULT_START,
            max_value=DEFAULT_END,
            key="sim_dates",
        )
    with s3:
        sel_hours = st.selectbox(
            "Operating Hours (IST)",
            options=OPERATING_HOURS_OPTIONS,
            key="sim_hrs",
        )
    with s4:
        sel_exp = st.selectbox(
            "Experiment Group",
            options=["All", "free_delivery", "control"],
            key="sim_exp_grp",
        )

    sel_weeks = st.multiselect(
        "Filter Specific Weeks (Optional; empty = all weeks in date range)",
        options=[9, 10, 11, 12, 13, 14, 15, 16],
        format_func=lambda w: f"Week {w}",
        key="sim_weeks",
    )

    # Step 2: Operational, Pricing & Demand Assumptions
    st.markdown("**Step 2: Configure Hypothetical Cost, Pricing & Demand Levers**")
    c1, c2, c3 = st.columns(3)
    with c1:
        sim_spc = st.slider("Night Stores Open per City", 1, 4, int(st.session_state.get("sim_spc", 2)), 1, key="sim_spc", disabled=(sel_hours == "Day (06:00–23:59 IST)"))
        sim_scost = st.slider("Store Operating Cost (₹ / store-night)", 0.0, 4000.0, float(st.session_state.get("sim_scost", 2300.0)), 100.0, key="sim_scost", disabled=(sel_hours == "Day (06:00–23:59 IST)"))
        sim_prorate = st.checkbox("Prorate store cost 50% for 2-hr night bands", value=True, key="sim_prorate", disabled=(sel_hours not in ("Early Night (00:00–01:59 IST)", "Late Night (02:00–03:59 IST)")))
    with c2:
        sim_fee = st.slider("Delivery Fee (₹ / order)", 0.0, 60.0, float(st.session_state.get("sim_fee", 25.0)), 5.0, key="sim_fee")
        sim_rider = st.slider("Rider Cost (₹ / order)", 20.0, 90.0, float(st.session_state.get("sim_rider", 58.0)), 2.0, key="sim_rider")
        sim_pack = st.slider("Packaging Cost (₹ / order)", 0.0, 20.0, float(st.session_state.get("sim_pack", 7.0)), 0.5, key="sim_pack")
    with c3:
        sim_mov = st.slider("Minimum Order Value Target (₹)", 0.0, 1000.0, float(st.session_state.get("sim_mov", 499.0)), 50.0, key="sim_mov")
        sim_aov = st.slider("Assumed AOV Change (%)", -30.0, 50.0, float(st.session_state.get("sim_aov", 10.0)), 5.0, key="sim_aov")
        sim_vol = st.slider(
            "Explicit Demand Volume Change (%)",
            -60.0, 60.0, float(st.session_state.get("sim_vol", 0.0)), 5.0, key="sim_vol",
            help="Fee changes never auto-modify demand. Configure your explicit demand sensitivity assumption here.",
        )

    if isinstance(sel_dates, tuple) and len(sel_dates) == 2:
        d_start, d_end = sel_dates[0].isoformat(), sel_dates[1].isoformat()
    else:
        single_d = sel_dates[0] if isinstance(sel_dates, tuple) else sel_dates
        d_start = d_end = single_d.isoformat()

    params = ScenarioParams(
        cities=tuple(sel_cities),
        date_start=d_start,
        date_end=d_end,
        weeks=tuple(sel_weeks),
        operating_hours=sel_hours,
        experiment_group=sel_exp,
        delivery_fee_inr=float(sim_fee),
        rider_cost_inr=float(sim_rider),
        packaging_cost_inr=float(sim_pack),
        store_cost_per_night_inr=float(sim_scost),
        night_stores_per_city=int(sim_spc),
        mov_target_inr=float(sim_mov),
        aov_change_pct=float(sim_aov),
        demand_change_pct=float(sim_vol),
        prorate_store_cost_for_partial_night=bool(sim_prorate),
        is_hypothetical_mode=True,
    )
    current_sig = params.signature()

    # Action Controls
    is_busy = st.session_state.get("sim_computing", False)
    b1, b2, b3, b4 = st.columns([1.6, 1.4, 1.4, 1.6])
    with b1:
        show_clicked = st.button("Show Results", type="primary", width="stretch", disabled=is_busy, key="sim_show_results")
    with b2:
        save_disabled = ("sim_result" not in st.session_state) or st.session_state["sim_result"].get("empty", True)
        save_clicked = st.button("Save to Compare", width="stretch", disabled=save_disabled, key="sim_save_btn")
    with b3:
        st.button("Reset Scenario", width="stretch", key="sim_reset_btn", on_click=_reset_sim_state)
    with b4:
        def _clear_sim_results() -> None:
            st.session_state.pop("sim_result", None)
            st.session_state["sim_explain_open"] = False
            st.session_state["sim_error_msgs"] = []
        st.button("Run Another Scenario", width="stretch", key="sim_clear_res_btn", on_click=_clear_sim_results)

    if show_clicked:
        st.session_state["sim_computing"] = True
        try:
            with st.spinner("Validating inputs and calculating scenario against DuckDB dataset..."):
                res = run_scenario_calculation(params)
            if not res["ok"]:
                st.session_state["sim_error_msgs"] = res["errors"]
                st.session_state.pop("sim_result", None)
            else:
                st.session_state["sim_error_msgs"] = []
                st.session_state["sim_run_counter"] += 1
                res["run_number"] = st.session_state["sim_run_counter"]
                st.session_state["sim_result"] = res
                st.session_state["sim_explain_open"] = False  # Reset hidden explanation for fresh result
                st.session_state["sim_scroll_now"] = True
        finally:
            st.session_state["sim_computing"] = False

    if save_clicked and "sim_result" in st.session_state:
        r = st.session_state["sim_result"]
        rp: ScenarioParams = r["params"]
        st.session_state["sim_saved_scenarios"].append({
            "Run #": r["run_number"],
            "Cities": ", ".join(rp.cities),
            "Hours": rp.operating_hours,
            "Fee (₹)": r["projected"]["avg_delivery_fee"],
            "Rider (₹)": r["projected"]["avg_rider_cost"],
            "Stores": r["projected"]["stores_open"],
            "Projected Orders": r["projected"]["orders"],
            "Projected CM (₹)": r["projected"]["contribution_margin"],
            "CM / Order (₹)": r["projected"]["cm_per_order"],
            "Delta vs Baseline (₹)": r["delta_cm"],
        })
        st.success(f"Saved Run #{r['run_number']} to the Saved Scenario Comparison tab.")

    for err in st.session_state.get("sim_error_msgs", []):
        st.error(err)

    if "sim_result" in st.session_state:
        st.markdown("---")
        if st.session_state.pop("sim_scroll_now", False):
            scroll_to_anchor("results_anchor_sim")
        render_scenario_results_panel(
            result=st.session_state["sim_result"],
            current_signature=current_sig,
            state_prefix="sim",
            t=t,
            show_saved_comparisons=True,
        )
    elif not st.session_state.get("sim_error_msgs"):
        st.info("Configure your cities, operating hours, and cost assumptions above, then click **Show Results** to run a live calculation.")
