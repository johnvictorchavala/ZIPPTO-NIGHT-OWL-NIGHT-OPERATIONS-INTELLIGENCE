"""Page 2: Night vs Day Operational & Financial Analysis with Show Results & Explain."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.components.results_panel import render_scenario_results_panel, scroll_to_anchor
from dashboard.components.widgets import fmt_inr, metric_card, note_panel, render_plotly_with_export, render_smart_empty_state, section_heading
from src.metrics import GlobalFilter, get_filtered_night_day_metrics, get_hourly_profile
from src.scenario_engine import OPERATING_HOURS_OPTIONS, ScenarioParams, run_scenario_calculation


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Night (00:00–04:00 IST) vs Day (06:00–23:59 IST) Comparison")

    # Always compare BOTH Night and Day windows cleanly; never hide one side if global Hour Band is narrowed!
    cmp_gf = GlobalFilter(
        cities=gf.cities,
        date_start=gf.date_start,
        date_end=gf.date_end,
        weeks=gf.weeks,
        hour_band="All",
        segment="All",
        experiment_group=gf.experiment_group,
        stores=gf.stores,
        customer_segment=gf.customer_segment,
    )
    if gf.hour_band != "All":
        note_panel(
            "Filter Scope Note — Comparing Both Night & Day Windows",
            f"Your global sidebar Hour Band is set to <strong>{gf.hour_band}</strong>. "
            "To keep the Night vs Day comparison mathematically complete, the summary table and hourly charts below apply your Cities, Dates, Weeks, Experiment, Stores, and Customer filters while showing <strong>both</strong> Night (00:00–04:00 IST) and Day (06:00–23:59 IST). "
            "Use the <strong>Custom Window Breakdown</strong> section below to isolate a single hour band.",
            tone="accent",
        )
    if gf.experiment_group != "All" or gf.customer_segment != "All":
        note_panel(
            "Fixed Night Store Cost Scope Notice",
            f"Filtering by <strong>Experiment = {gf.experiment_group}</strong> or <strong>Customer = {gf.customer_segment}</strong> keeps 100% of dark-store fixed overhead attached to the Night row. "
            "Use <strong>Show Results</strong> below to inspect Variable CM/order alongside fully-loaded CM/order.",
            tone="warn",
        )

    nd_df = get_filtered_night_day_metrics(cmp_gf)
    hr_df = get_hourly_profile(cmp_gf)

    if nd_df.empty:
        render_smart_empty_state(gf, "Night vs Day order records")
        return

    night_r = nd_df[nd_df["is_night"] == True]
    day_r = nd_df[nd_df["is_night"] == False]

    c = st.columns(4)
    with c[0]:
        n_o = int(night_r["orders"].iloc[0]) if not night_r.empty else 0
        d_o = int(day_r["orders"].iloc[0]) if not day_r.empty else 0
        metric_card("Order Volume (Night | Day)", f"{n_o:,} | {d_o:,}", f"Total: {n_o + d_o:,} orders")
    with c[1]:
        n_a = float(night_r["aov"].iloc[0]) if not night_r.empty else 0.0
        d_a = float(day_r["aov"].iloc[0]) if not day_r.empty else 0.0
        metric_card("AOV (Night vs Day)", f"{fmt_inr(n_a, 2)} vs {fmt_inr(d_a, 2)}", "Gross GMV / order")
    with c[2]:
        n_s = float(night_r["on_time_pct"].iloc[0]) if not night_r.empty else 0.0
        d_s = float(day_r["on_time_pct"].iloc[0]) if not day_r.empty else 0.0
        metric_card("On-Time % (Night vs Day)", f"{n_s:.2f}% vs {d_s:.2f}%", "15-min night SLA vs 10-min day")
    with c[3]:
        n_cm = float(night_r["cm_per_order"].iloc[0]) if not night_r.empty else 0.0
        d_cm = float(day_r["cm_per_order"].iloc[0]) if not day_r.empty else 0.0
        metric_card("CM / Order (Night vs Day)", f"{fmt_inr(n_cm, 2)} vs {fmt_inr(d_cm, 2)}", "Includes zero-order store-nights")

    disp = nd_df[[
        "segment", "orders", "gross_gmv", "net_gmv", "aov", "on_time_pct",
        "refund_rate_pct", "discounts", "rider_cost", "packaging_cost", "night_store_cost", "contribution_margin", "cm_per_order"
    ]].copy()
    disp.columns = [
        "Window", "Orders", "Gross GMV (₹)", "Net GMV (₹)", "AOV (₹)", "On-Time %",
        "Refund %", "Discounts (₹)", "Rider Cost (₹)", "Packaging (₹)", "Store Fixed (₹)", "Contribution Margin (₹)", "CM / Order (₹)"
    ]
    st.dataframe(
        disp.style.format({
            "Orders": "{:,}", "Gross GMV (₹)": "₹{:,.2f}", "Net GMV (₹)": "₹{:,.2f}",
            "AOV (₹)": "₹{:,.2f}", "On-Time %": "{:.2f}%", "Refund %": "{:.2f}%",
            "Discounts (₹)": "₹{:,.2f}", "Rider Cost (₹)": "₹{:,.2f}", "Packaging (₹)": "₹{:,.2f}",
            "Store Fixed (₹)": "₹{:,.2f}", "Contribution Margin (₹)": "₹{:,.2f}", "CM / Order (₹)": "₹{:,.2f}",
        }),
        width="stretch",
        hide_index=True,
    )

    csv_bytes = disp.to_csv(index=False).encode("utf-8")
    st.download_button("Export Night vs Day Comparison (CSV)", csv_bytes, "zippto_night_vs_day.csv", "text/csv")

    if not hr_df.empty:
        col1, col2 = st.columns(2)
        with col1:
            hr_df["Window"] = hr_df["is_night"].map({True: "Night (00–04)", False: "Day (06–23)"})
            fig_h = px.bar(
                hr_df, x="order_hour", y="orders", color="Window",
                color_discrete_map={"Night (00–04)": t["night"], "Day (06–23)": t["day"]},
                title="Hourly Order Volume (04:00–05:59 Closed)",
                labels={"order_hour": "Hour (IST)", "orders": "Orders"},
            )
            fig_h.update_xaxes(dtick=2)
            render_plotly_with_export(fig_h, t, "nd_hourly_vol", 340, description="Shows hourly distribution of cleaned delivered orders in IST.")
        with col2:
            fig_sla = px.line(
                hr_df, x="order_hour", y="on_time_pct", markers=True,
                color_discrete_sequence=[t["accent"]],
                title="Hourly On-Time Delivery %",
                labels={"order_hour": "Hour (IST)", "on_time_pct": "On-Time %"},
            )
            fig_sla.update_xaxes(dtick=2)
            render_plotly_with_export(fig_sla, t, "nd_hourly_sla", 340, description="Tracks SLA compliance by hour of day (15m night vs 10m day promise).")

    # Interactive "Show Results" for focused Night/Day slice calculation + Understand These Results
    section_heading("Run Custom Window Breakdown (Actual Historical Data)")
    fc1, fc2, fc3 = st.columns([2, 1.5, 1.5])
    with fc1:
        nd_win = st.selectbox("Focus Operating Hours (Custom Override)", options=OPERATING_HOURS_OPTIONS, key="nd_focus_hrs")
    with fc2:
        nd_exp = st.selectbox("Experiment Arm (Custom Override)", options=["All", "free_delivery", "control"], key="nd_focus_exp")
    with fc3:
        st.markdown("<div style='height:1.75rem;'></div>", unsafe_allow_html=True)
        nd_show = st.button("Show Results", type="primary", width="stretch", key="nd_show_results")

    nd_overrides = []
    hb_to_op = {
        "All": "All Operating Hours (00:00–23:59 IST)",
        "Night (00:00–04:00 IST)": "Night (00:00–04:00 IST)",
        "00:00–01:59 (Early Night)": "Early Night (00:00–01:59 IST)",
        "02:00–03:59 (Late Night)": "Late Night (02:00–03:59 IST)",
        "Day (06:00–23:59 IST)": "Day (06:00–23:59 IST)",
    }
    if nd_win != hb_to_op.get(gf.hour_band, gf.hour_band):
        nd_overrides.append(f"Custom Hours = <strong>{nd_win}</strong> (global sidebar = {gf.hour_band})")
    if nd_exp != gf.experiment_group:
        nd_overrides.append(f"Custom Experiment = <strong>{nd_exp}</strong> (global sidebar = {gf.experiment_group})")
    if nd_overrides:
        note_panel(
            "Custom Analysis Uses Different Filters Than Global Sidebar",
            "Inherited from sidebar: Cities, Date Range, Weeks, Stores, Customer Behaviour. Overrides in this panel: " + " | ".join(nd_overrides) + ".",
            tone="warn",
        )

    nd_params = ScenarioParams(
        cities=gf.cities,
        date_start=gf.date_start or "2026-09-28",
        date_end=gf.date_end or "2026-11-22",
        weeks=gf.weeks,
        operating_hours=nd_win,
        experiment_group=nd_exp,
        stores=gf.stores,
        customer_segment=gf.customer_segment,
        is_hypothetical_mode=False,
    )
    if nd_show:
        with st.spinner("Executing actual DuckDB query for selected window..."):
            nd_res = run_scenario_calculation(nd_params)
        if not nd_res["ok"]:
            for e in nd_res["errors"]:
                st.error(e)
            st.session_state.pop("nd_result", None)
        else:
            st.session_state["nd_run_no"] = st.session_state.get("nd_run_no", 0) + 1
            nd_res["run_number"] = st.session_state["nd_run_no"]
            st.session_state["nd_result"] = nd_res
            st.session_state["nd_explain_open"] = False
            st.session_state["nd_scroll"] = True

    if "nd_result" in st.session_state:
        if st.session_state.pop("nd_scroll", False):
            scroll_to_anchor("results_anchor_nd")
        render_scenario_results_panel(st.session_state["nd_result"], nd_params.signature(), "nd", t)

    n_rider_avg = (float(night_r["rider_cost"].iloc[0]) / n_o) if (not night_r.empty and n_o > 0) else 0.0
    d_rider_avg = (float(day_r["rider_cost"].iloc[0]) / d_o) if (not day_r.empty and d_o > 0) else 0.0
    n_rr = float(night_r["refund_rate_pct"].iloc[0]) if not night_r.empty else 0.0
    d_rr = float(day_r["refund_rate_pct"].iloc[0]) if not day_r.empty else 0.0
    aov_gap = d_a - n_a
    note_panel(
        "Why Night & Day Operations Diverge (Active Slice Actuals)",
        f"1) <strong>Traffic &amp; SLA Promise:</strong> Night achieves <strong>{n_s:.2f}%</strong> on-time (15-min SLA) vs Day's <strong>{d_s:.2f}%</strong> (10-min SLA).<br>"
        f"2) <strong>Cost Premium:</strong> Night riders average <strong>{fmt_inr(n_rider_avg, 2)}/order</strong> (vs Day's <strong>{fmt_inr(d_rider_avg, 2)}/order</strong>) plus fixed store-night shift overhead (₹2,300/night-enabled store-night).<br>"
        f"3) <strong>Basket &amp; Quality:</strong> Night AOV ({fmt_inr(n_a, 2)}) differs from Day ({fmt_inr(d_a, 2)}) by <strong>{fmt_inr(aov_gap, 2)}</strong>, with refund rate <strong>{n_rr:.2f}%</strong> vs <strong>{d_rr:.2f}%</strong>.",
        tone="accent",
    )
