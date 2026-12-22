"""Page 1: Executive Command Centre with Interactive KPI, Alert, and Chart Explanations."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.explanations import METRIC_EXPLANATIONS, render_explanation_box
from dashboard.components.results_panel import render_scenario_results_panel, scroll_to_anchor
from dashboard.components.widgets import (
    fmt_inr,
    fmt_inr_compact,
    metric_card,
    note_panel,
    render_plotly_with_export,
    render_smart_empty_state,
    section_heading,
)
from src.metrics import (
    GlobalFilter,
    get_daily_and_weekly_trends,
    get_filtered_city_metrics,
    get_filtered_city_retention,
    get_filtered_night_day_metrics,
)
from src.scenario_engine import OPERATING_HOURS_OPTIONS, ScenarioParams, run_scenario_calculation


def _go_to_simulator() -> None:
    st.session_state["nav_section"] = "Decision & AI"
    st.session_state["nav_page_pill"] = "9. Business Scenario Simulator"


def _map_hour_band_to_scenario(hb: str) -> str:
    if hb == "Night (00:00–04:00 IST)":
        return OPERATING_HOURS_OPTIONS[0]
    if hb == "00:00–01:59 (Early Night)":
        return OPERATING_HOURS_OPTIONS[1]
    if hb == "02:00–03:59 (Late Night)":
        return OPERATING_HOURS_OPTIONS[2]
    if hb == "Day (06:00–23:59 IST)":
        return OPERATING_HOURS_OPTIONS[3]
    return OPERATING_HOURS_OPTIONS[4]


def _explain_button(key_name: str, btn_id: str) -> None:
    if st.button("Explain", key=f"exp_btn_{btn_id}", width="stretch"):
        st.session_state["active_exec_explain"] = key_name


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    q12 = bundle["questions_12"]
    exp = bundle["experiment"]["stats"]

    nd_df = get_filtered_night_day_metrics(gf)
    city_df = get_filtered_city_metrics(gf)
    city_ret_df = get_filtered_city_retention(gf)
    daily_df, weekly_df = get_daily_and_weekly_trends(gf, since_launch_only=False)

    if nd_df.empty:
        render_smart_empty_state(gf, "executive order records")
        return

    night_row = nd_df[nd_df["is_night"] == True]
    day_row = nd_df[nd_df["is_night"] == False]

    n_orders = int(night_row["orders"].iloc[0]) if not night_row.empty else 0
    d_orders = int(day_row["orders"].iloc[0]) if not day_row.empty else 0
    tot_sl = n_orders + d_orders
    night_share = (n_orders / tot_sl * 100.0) if tot_sl else 0.0
    net_gmv_sl = float(nd_df["net_gmv"].sum())
    tot_gross_gmv = float(nd_df["gross_gmv"].sum())
    tot_refunds = float(nd_df["refunded_gmv"].sum())
    overall_refund_pct = (tot_refunds / tot_gross_gmv * 100.0) if tot_gross_gmv else 0.0

    n_cm = float(night_row["cm_per_order"].iloc[0]) if not night_row.empty else 0.0
    d_cm = float(day_row["cm_per_order"].iloc[0]) if not day_row.empty else 0.0
    n_ot = float(night_row["on_time_pct"].iloc[0]) if not night_row.empty else 0.0
    d_ot = float(day_row["on_time_pct"].iloc[0]) if not day_row.empty else 0.0
    n_rr = float(night_row["refund_rate_pct"].iloc[0]) if not night_row.empty else 0.0

    if not city_ret_df.empty and city_ret_df["night_customers"].sum() > 0:
        repeat_pct = float(city_ret_df["repeat_customers"].sum() * 100.0 / city_ret_df["night_customers"].sum())
    else:
        repeat_pct = 0.0

    section_heading("Quick Actions: Calculate & Explain Active Filter Results")
    qa1, qa2, qa3 = st.columns([1.4, 1.4, 1.7])
    exec_params = ScenarioParams(
        cities=gf.cities,
        date_start=gf.date_start or "2026-09-28",
        date_end=gf.date_end or "2026-11-22",
        weeks=gf.weeks,
        operating_hours=_map_hour_band_to_scenario(gf.hour_band),
        experiment_group=gf.experiment_group,
        stores=gf.stores,
        customer_segment=gf.customer_segment,
        is_hypothetical_mode=False,
    )
    with qa1:
        exec_show_clicked = st.button("Show Results", type="primary", width="stretch", key="exec_show_results")
    with qa2:
        exec_exp_clicked = st.button("Explain Results", width="stretch", key="exec_quick_explain")
    with qa3:
        st.button("Open Scenario Simulator", width="stretch", key="exec_open_sim", on_click=_go_to_simulator)

    if exec_show_clicked or exec_exp_clicked:
        with st.spinner("Calculating exact results for your active filters in DuckDB..."):
            exec_res = run_scenario_calculation(exec_params)
        if exec_res["ok"]:
            st.session_state["exec_run_no"] = st.session_state.get("exec_run_no", 0) + 1
            exec_res["run_number"] = st.session_state["exec_run_no"]
            st.session_state["exec_result"] = exec_res
            st.session_state["exec_explain_open"] = True if exec_exp_clicked else False
            st.session_state["exec_scroll"] = True
        else:
            for err in exec_res["errors"]:
                st.error(err)

    if "exec_result" in st.session_state:
        if st.session_state.pop("exec_scroll", False):
            scroll_to_anchor("results_anchor_exec")
        render_scenario_results_panel(st.session_state["exec_result"], exec_params.signature(), "exec", t)
        st.markdown("---")

    # Scope-difference & fixed store overhead notices
    is_filtered_scope = (
        len(gf.cities) != 4
        or (gf.date_start or "2026-09-28") != "2026-09-28"
        or (gf.date_end or "2026-11-22") != "2026-11-22"
        or bool(gf.weeks)
        or gf.hour_band != "All"
        or gf.experiment_group != "All"
        or bool(gf.stores)
        or gf.customer_segment != "All"
    )
    if gf.experiment_group != "All" or gf.customer_segment != "All":
        note_panel(
            "Fixed Night Store Cost Scope Notice",
            f"Active filter includes <strong>Experiment = {gf.experiment_group}</strong> / <strong>Customer = {gf.customer_segment}</strong>. "
            "100% of dark-store fixed night overhead remains charged against this subset (cannot be split by user cohort without an allocation rule). "
            "Click <strong>Show Results</strong> above to inspect Variable CM/order alongside fully-loaded CM/order.",
            tone="warn",
        )
    if is_filtered_scope:
        off_n = [r for r in bundle["night_vs_day"] if r["is_night"]][0]
        off_d = [r for r in bundle["night_vs_day"] if not r["is_night"]][0]
        note_panel(
            "Active Filtered Slice vs Official Post-Launch Baseline",
            f"<strong>Official Baseline (2026-09-28 to 2026-11-22, W9–W16, All 4 Cities):</strong> "
            f"Night <strong>{int(off_n['orders']):,}</strong> ord ({fmt_inr(off_n['contribution_margin_per_order'], 2)}/ord) | "
            f"Day <strong>{int(off_d['orders']):,}</strong> ord (+{fmt_inr(off_d['contribution_margin_per_order'], 2)}/ord) | "
            f"Net GMV <strong>{fmt_inr_compact(float(off_n['net_gmv']) + float(off_d['net_gmv']))}</strong>.<br>"
            f"<strong>Active Filtered Slice ({gf.date_start or '2026-09-28'} to {gf.date_end or '2026-11-22'}, {(', '.join(f'W{w}' for w in gf.weeks)) if gf.weeks else 'W9–W16'}):</strong> "
            f"Night <strong>{n_orders:,}</strong> ord ({fmt_inr(n_cm, 2)}/ord, Δ {n_orders - int(off_n['orders']):+,} ord) | "
            f"Day <strong>{d_orders:,}</strong> ord ({fmt_inr(d_cm, 2)}/ord, Δ {d_orders - int(off_d['orders']):+,} ord) | "
            f"Net GMV <strong>{fmt_inr_compact(net_gmv_sl)}</strong> (Δ {fmt_inr_compact(net_gmv_sl - (float(off_n['net_gmv']) + float(off_d['net_gmv'])))}).",
            tone="accent",
        )

    section_heading("Executive Command Centre KPIs (Click 'Explain' under any KPI or Alert)")

    r1 = st.columns(5)
    with r1[0]:
        metric_card("Cleaned Delivered [16-Wk Official]", f"{q12['q1_delivered_orders']:,}", f"{tot_sl:,} post-launch in active slice", tone="accent")
        _explain_button("Cleaned Delivered Orders (16 Wks)", "k1")
    with r1[1]:
        metric_card("Night Orders (Slice)", f"{n_orders:,}", f"Share: {night_share:.2f}% ({d_orders:,} day)", tone="night")
        _explain_button("Night Orders (Slice)", "k2")
    with r1[2]:
        metric_card("Net GMV (Active Slice)", fmt_inr_compact(net_gmv_sl), fmt_inr(net_gmv_sl, 0), tone="day")
        _explain_button("Net GMV (Since Launch)", "k3")
    with r1[3]:
        cls = "txt-pos" if n_cm >= 0 else "txt-neg"
        metric_card("Night CM / Order (Slice)", fmt_inr(n_cm, 2), f"<span class='{cls}'>Incl. fixed store cost</span>", tone="pos" if n_cm >= 0 else "neg")
        _explain_button("Night CM / Order", "k4")
    with r1[4]:
        d_cls = "txt-pos" if d_cm >= 0 else "txt-neg"
        metric_card("Day CM / Order (Slice)", f"+{fmt_inr(d_cm, 2)}" if d_cm >= 0 else fmt_inr(d_cm, 2), f"<span class='{d_cls}'>{'Profitable slice' if d_cm >= 0 else 'Deficit slice'}</span>", tone="pos" if d_cm >= 0 else "neg")
        _explain_button("Day CM / Order", "k5")

    r2 = st.columns(5)
    with r2[0]:
        metric_card("Night Repeat Rate (Slice)", f"{repeat_pct:.2f}%", "2+ night orders / ≥1 order", tone="pos" if repeat_pct >= 60 else "warn")
        _explain_button("Night Repeat Rate", "k6")
    with r2[1]:
        metric_card("On-Time % (Night | Day)", f"{n_ot:.1f}% | {d_ot:.1f}%", "15m night SLA vs 10m day", tone="night")
        _explain_button("On-Time % (Night | Day)", "k7")
    with r2[2]:
        metric_card("Refund Rate (All | Night)", f"{overall_refund_pct:.2f}% | {n_rr:.2f}%", "Refunded GMV % of Gross GMV", tone="warn" if n_rr > 2.2 else "pos")
        _explain_button("Refund Rate (All | Night)", "k8")
    with r2[3]:
        metric_card("Experiment Lift [Official RCT]", f"+{exp['lift_pct']:.2f}%", f"ITT 42k users | 95% CI [{exp['lift_ci_95_pct'][0]:.1f}%, {exp['lift_ci_95_pct'][1]:.1f}%]", tone="accent")
        _explain_button("Experiment Lift (ITT)", "k9")
    with r2[4]:
        tot_cm = float(nd_df["contribution_margin"].sum())
        metric_card("Combined Net CM (Slice)", fmt_inr_compact(tot_cm), f"Night: {fmt_inr_compact(float(night_row['contribution_margin'].iloc[0]) if not night_row.empty else 0.0)}", tone="pos" if tot_cm >= 0 else "neg")
        _explain_button("Night CM / Order", "k10")

    # Business Alerts
    section_heading("Automated Business Alerts")
    a1, a2, a3 = st.columns(3)
    with a1:
        note_panel(
            "Alert 1: Night Unit Economics [Active Slice]",
            f"Night operations {'earn' if n_cm >= 0 else 'lose'} <strong>{fmt_inr(n_cm, 2)}/order</strong> ({n_orders:,} orders) while Day earns <strong>{fmt_inr(d_cm, 2)}/order</strong> ({d_orders:,} orders).",
            tone="neg" if n_cm < 0 else "pos",
        )
        _explain_button("Alert 1: Night Unit Economics Deficit", "a1")
    with a2:
        night_cities = city_df[city_df["is_night"] == True].sort_values("cm_per_order")
        if not night_cities.empty:
            w = night_cities.iloc[0]
            note_panel(
                f"Alert 2: Worst City Burn [Active Slice] — {w['city']}",
                f"<strong>{w['city']}</strong> is at <strong>{fmt_inr(w['cm_per_order'], 2)}/order</strong> across {int(w['orders']):,} night orders in the active slice.",
                tone="warn" if w["cm_per_order"] < 0 else "pos",
            )
            _explain_button("Alert 2: Worst City Burn", "a2")
    with a3:
        note_panel(
            "Alert 3: Free-Delivery Erosion [Official Full RCT]",
            f"Across all 42,000 assigned users (unaffected by sidebar filters), free delivery raised order frequency <strong>+{exp['lift_pct']:.2f}%</strong> (p={exp['welch_p_value']:.2e}), but cut variable CM/user from ₹{exp['var_cm_per_user_control']:.2f} to ₹{exp['var_cm_per_user_treatment']:.2f}.",
            tone="neg",
        )
        _explain_button("Alert 3: Free-Delivery Margin Erosion", "a3")

    # Interactive Explanation Panel (reflects clicked KPI/Alert AND active filter scope)
    section_heading("Interactive Metric & Alert Explanation Inspector")
    exp_keys = list(METRIC_EXPLANATIONS.keys())
    default_key = st.session_state.get("active_exec_explain", exp_keys[3])
    if default_key not in exp_keys:
        default_key = exp_keys[0]
    sel_explain = st.selectbox("Inspect any KPI, Alert, or Business Metric", options=exp_keys, index=exp_keys.index(default_key), key="exec_explain_sel")
    st.session_state["active_exec_explain"] = sel_explain
    active_vals = {
        "Cleaned Delivered Orders (16 Wks)": f"{q12['q1_delivered_orders']:,} [16-Wk Official]; {tot_sl:,} in active post-launch slice",
        "Night Orders (Slice)": f"{n_orders:,} ({night_share:.2f}% share of slice)",
        "Net GMV (Since Launch)": fmt_inr(net_gmv_sl, 2),
        "Night CM / Order": f"{fmt_inr(n_cm, 2)}/order" if not night_row.empty else "N/A (Night excluded)",
        "Day CM / Order": f"{fmt_inr(d_cm, 2)}/order" if not day_row.empty else "N/A (Day excluded)",
        "Night Repeat Rate": f"{repeat_pct:.2f}%",
        "On-Time % (Night | Day)": f"{n_ot:.2f}% Night | {d_ot:.2f}% Day",
        "Refund Rate (All | Night)": f"{overall_refund_pct:.2f}% All | {n_rr:.2f}% Night",
        "Experiment Lift (ITT)": f"+{exp['lift_pct']:.2f}% [Official Full RCT, 42,000 assigned users]",
        "Alert 1: Night Unit Economics Deficit": f"Night {fmt_inr(n_cm, 2)}/order vs Day {fmt_inr(d_cm, 2)}/order",
        "Alert 2: Worst City Burn": f"{night_cities.iloc[0]['city']} ({fmt_inr(night_cities.iloc[0]['cm_per_order'], 2)}/order)" if not night_cities.empty else "N/A",
        "Alert 3: Free-Delivery Margin Erosion": f"Treatment ₹{exp['var_cm_per_user_treatment']:.2f} vs Control ₹{exp['var_cm_per_user_control']:.2f} [Official Full RCT]",
    }
    scope_desc = (
        f"Cities: {', '.join(gf.cities)} | Dates: {gf.date_start or '2026-09-28'} to {gf.date_end or '2026-11-22'} | "
        f"Hour Band: {gf.hour_band} | Experiment: {gf.experiment_group} | Customer: {gf.customer_segment}"
    )
    render_explanation_box(
        sel_explain,
        active_value=active_vals.get(sel_explain),
        active_scope=("Official Full Dataset (unaffected by sidebar filters)" if "Official" in active_vals.get(sel_explain, "") else scope_desc),
    )

    section_heading("Performance Trends & Four-City Comparison (Click any chart element to inspect)")
    c1, c2 = st.columns(2)
    with c1:
        wk_night = weekly_df[(weekly_df["segment"] == "Night") & (weekly_df["week_num"] >= 9)]
        wk_avg_n = wk_night["orders"].mean() if not wk_night.empty else 0.0
        fig_wk = px.line(
            weekly_df, x="week_num", y="orders", color="segment", markers=True,
            color_discrete_map={"Night": t["night"], "Day": t["day"]},
            title="Weekly Order Volume Trend (Weeks 1–16 IST; Pre-Launch Shown)",
            labels={"week_num": "Week Number", "orders": "Delivered Orders", "segment": "Window"},
        )
        fig_wk.add_vline(x=9, line_dash="dash", line_color=t["warning"])
        render_plotly_with_export(
            fig_wk, t, "exec_wk_trend", 330,
            description="Tracks weekly delivered order volume for Day vs Night across Weeks 1–16 IST (filtered by Cities, Stores, Experiment, and Customer).",
            pattern_note=f"Weeks 1–8 have zero night orders; post-launch weeks in the active slice average {wk_avg_n:,.0f} night orders/week.",
        )

    with c2:
        fig_cm = px.bar(
            nd_df, x="segment", y="contribution_margin", color="segment",
            text=[f"{fmt_inr_compact(v)} ({fmt_inr(c, 2)}/ord)" for v, c in zip(nd_df["contribution_margin"], nd_df["cm_per_order"])],
            color_discrete_map={"Night (00:00–04:00 IST)": t["negative"], "Day (06:00–23:59 IST)": t["positive"]},
            title="Night vs Day Contribution Margin (Active Slice)",
            labels={"segment": "", "contribution_margin": "Contribution Margin (₹)"},
        )
        fig_cm.add_hline(y=0, line_dash="dot", line_color=t["border"])
        fig_cm.update_traces(textposition="auto", showlegend=False)
        n_cm_tot = float(night_row["contribution_margin"].iloc[0]) if not night_row.empty else 0.0
        d_cm_tot = float(day_row["contribution_margin"].iloc[0]) if not day_row.empty else 0.0
        render_plotly_with_export(
            fig_cm, t, "exec_cm_cmp", 330,
            description="Compares Contribution Margin (₹) between Night and Day in the active filter slice.",
            pattern_note=f"Active slice totals — Day: {fmt_inr_compact(d_cm_tot)} ({fmt_inr(d_cm, 2)}/ord) | Night: {fmt_inr_compact(n_cm_tot)} ({fmt_inr(n_cm, 2)}/ord).",
        )

    c3, c4 = st.columns(2)
    with c3:
        city_rank = city_df.groupby("city", as_index=False).agg({"net_gmv": "sum", "orders": "sum"}).sort_values("net_gmv", ascending=False)
        fig_city = px.bar(
            city_rank, x="city", y="net_gmv",
            text=[fmt_inr_compact(v) for v in city_rank["net_gmv"]],
            color_discrete_sequence=[t["accent"]],
            title="City Net GMV Ranking (Active Slice)",
            labels={"city": "City", "net_gmv": "Net GMV (₹)"},
        )
        fig_city.update_traces(textposition="outside")
        city_summary_str = " | ".join(f"{r['city']}: {fmt_inr_compact(r['net_gmv'])}" for _, r in city_rank.iterrows())
        render_plotly_with_export(
            fig_city, t, "exec_4city", 330,
            description="Ranks selected cities by Net GMV (Gross GMV minus linked refunds) inside the active filter slice.",
            city_note=f"Active slice ranking — {city_summary_str}.",
        )

    with c4:
        sl_daily = daily_df[daily_df["order_date"] >= pd.Timestamp("2026-09-28")]
        fig_rev = px.area(
            sl_daily, x="order_date", y="net_gmv", color="segment",
            color_discrete_map={"Night": t["night"], "Day": t["day"]},
            title="Daily Net GMV Trajectory (Active Slice, Since Launch)",
            labels={"order_date": "Date (IST)", "net_gmv": "Net GMV (₹)", "segment": "Window"},
        )
        render_plotly_with_export(
            fig_rev, t, "exec_rev", 330,
            description=f"Day-by-day Net GMV across {sl_daily['order_date'].nunique()} post-launch day(s) in the active slice (Total: {fmt_inr_compact(float(sl_daily['net_gmv'].sum()))}).",
            pattern_note="Reflects weekly seasonality within the active filter selection.",
        )
