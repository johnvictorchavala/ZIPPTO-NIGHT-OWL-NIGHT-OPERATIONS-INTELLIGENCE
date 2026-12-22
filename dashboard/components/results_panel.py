"""Reusable interactive Results & 'Understand These Results' panel for Show Results workflows."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from dashboard.components.widgets import (
    fmt_inr,
    fmt_inr_compact,
    metric_card,
    note_panel,
    render_plotly_with_export,
    section_heading,
)
from src.scenario_engine import (
    ScenarioParams,
    build_eight_metric_explanations,
    build_official_vs_filtered_diff,
    build_scenario_comparison_df,
    build_scenario_pdf_bytes,
    generate_dynamic_result_explanation,
    get_official_baseline_for_hours,
)


def scroll_to_anchor(anchor_id: str) -> None:
    """Safely scroll viewport to the results section after Show Results click."""
    st.iframe(
        f"""
        <script>
        const el = window.parent.document.getElementById('{anchor_id}');
        if (el) {{ el.scrollIntoView({{behavior: 'smooth', block: 'start'}}); }}
        </script>
        """,
        height=1,
    )


def render_scenario_results_panel(
    result: dict,
    current_signature: str,
    state_prefix: str,
    t: dict[str, str],
    show_saved_comparisons: bool = False,
) -> None:
    """Render validated, newly calculated results + hidden-by-default 'Understand These Results'."""
    anchor_id = f"results_anchor_{state_prefix}"
    st.markdown(f'<div id="{anchor_id}"></div>', unsafe_allow_html=True)

    # Never silently display stale results as if freshly calculated
    if result.get("signature") != current_signature:
        note_panel(
            "Preferences Changed — Click 'Show Results' to Recalculate",
            "The controls above no longer match the results displayed below. "
            f"Below shows <strong>Run #{result.get('run_number', 1)}</strong> computed at <code>{result.get('run_timestamp_ist', '')}</code> "
            f"(hash <code>{result.get('signature', '')}</code>). Click <strong>Show Results</strong> to replace these with updated calculations.",
            tone="warn",
        )

    if result.get("empty"):
        st.warning(
            "No delivered orders match the selected filters and operating hours. "
            "Try expanding the date range, selecting additional cities, or resetting filters."
        )
        return

    p: ScenarioParams = result["params"]
    b = result["baseline"]
    pr = result["projected"]
    explanation = generate_dynamic_result_explanation(result)
    is_hypo = bool(p.is_hypothetical_mode)

    mode_banner = (
        '<div class="hypo-banner">HYPOTHETICAL SCENARIO RESULTS — User-defined assumptions applied on top of real historical baseline. Never mixed with official actuals.</div>'
        if is_hypo
        else '<div class="note-panel pos"><strong>VERIFIED HISTORICAL ACTUALS</strong> — Calculated directly from cleaned DuckDB Parquet records matching your selected preferences.</div>'
    )
    st.markdown(mode_banner, unsafe_allow_html=True)

    # Selected scenario summary strip
    run_no = result.get("run_number", 1)
    wk_txt = ", ".join(f"W{w}" for w in p.weeks) if p.weeks else "All Post-Launch Weeks (W9–W16)"
    store_txt = ", ".join(p.stores) if p.stores else "All stores"
    summary_html = (
        f"<strong>Run #{run_no}</strong> ({result.get('run_timestamp_ist', '')}) &bull; "
        f"<strong>Cities:</strong> {', '.join(p.cities)} &bull; "
        f"<strong>Dates:</strong> {p.date_start} to {p.date_end} ({wk_txt}) &bull; "
        f"<strong>Hours:</strong> {p.operating_hours} &bull; "
        f"<strong>Experiment:</strong> {p.experiment_group} &bull; "
        f"<strong>Stores:</strong> {store_txt} &bull; "
        f"<strong>Customer:</strong> {p.customer_segment}"
    )
    if is_hypo:
        summary_html += (
            f" &bull; <strong>Levers:</strong> Fee ₹{pr['avg_delivery_fee']:,.2f}, Rider ₹{pr['avg_rider_cost']:,.2f}, "
            f"Pack ₹{pr['avg_packaging_cost']:,.2f}, Store ₹{pr['store_cost_rate']:,.0f}/night × {pr['stores_open']} stores, "
            f"AOV {p.aov_change_pct:+.1f}%, Vol {p.demand_change_pct:+.1f}%"
        )
    st.markdown(f'<div class="note-panel">{summary_html}</div>', unsafe_allow_html=True)

    if b.get("fixed_store_cost_is_unallocated"):
        note_panel(
            "Fixed Night Store Cost Scope Notice (Cohort / Experiment Slice)",
            f"Because this result filters by <strong>Experiment = {p.experiment_group}</strong> or <strong>Customer = {p.customer_segment}</strong>, "
            f"100% of fixed dark-store overhead (<strong>{fmt_inr(pr['store_cost'], 0)}</strong>) remains attached — it cannot be attributed to one user cohort alone. "
            f"Inspect <strong>Variable CM / Order = {fmt_inr(pr['var_cm_per_order'], 2)}</strong> (excl. fixed store cost) alongside fully-loaded CM / Order.",
            tone="warn",
        )

    # Compare against Official Unfiltered Post-Launch Baseline whenever scope or levers differ
    official = get_official_baseline_for_hours(p.operating_hours)
    off_df, off_reasons, differs_from_official = build_official_vs_filtered_diff(result, official)
    if differs_from_official:
        op: ScenarioParams = official["params"]
        om = official["metrics"]
        reasons_html = "".join(f"<li>{r}</li>" for r in off_reasons)
        note_panel(
            f"Filtered / Custom Result vs Official Post-Launch Baseline ({official['ref_hours']})",
            f"<strong>Official Baseline:</strong> {op.date_start} to {op.date_end} (W9–W16, All 4 Cities, All Stores/Groups/Customers) &rarr; "
            f"<strong>{om['orders']:,} orders</strong> | Net GMV <strong>{fmt_inr_compact(om['net_gmv'])}</strong> | CM/ord <strong>{fmt_inr(om['cm_per_order'], 2)}</strong>.<br>"
            f"<strong>Selected Result:</strong> {p.date_start} to {p.date_end} ({wk_txt}) &rarr; "
            f"<strong>{pr['orders']:,} orders</strong> ({pr['orders'] - om['orders']:+,}) | Net GMV <strong>{fmt_inr_compact(pr['net_gmv'])}</strong> | CM/ord <strong>{fmt_inr(pr['cm_per_order'], 2)}</strong> ({pr['cm_per_order'] - om['cm_per_order']:+,.2f})."
            f"<ul style='margin:0.25rem 0 0.25rem 1.2rem;'>{reasons_html}</ul>",
            tone="accent",
        )
        with st.expander("View Full Official Baseline vs Selected Result Diff Table", expanded=False):
            st.dataframe(off_df, width="stretch", hide_index=True)

    # KPI Cards
    tag_prefix = "Projected " if is_hypo else ""
    r1 = st.columns(4)
    with r1[0]:
        metric_card(
            f"{tag_prefix}Total Orders",
            f"{pr['orders']:,}",
            f"Baseline: {b['orders']:,} ({result['delta_orders']:+,})",
        )
    with r1[1]:
        metric_card(
            f"{tag_prefix}Net GMV | Net Revenue",
            fmt_inr_compact(pr["net_revenue"]),
            f"Net GMV: {fmt_inr_compact(pr['net_gmv'])} | Rev Δ: {fmt_inr_compact(result['delta_net_revenue'])}",
        )
    with r1[2]:
        metric_card(
            f"{tag_prefix}Total Operating Costs",
            fmt_inr_compact(pr["total_operating_costs"]),
            f"Rider + Pack + Store | Δ: {fmt_inr_compact(result['delta_operating_costs'])}",
        )
    with r1[3]:
        cm_cls = "txt-pos" if pr["contribution_margin"] >= 0 else "txt-neg"
        metric_card(
            f"{tag_prefix}Contribution Margin",
            fmt_inr_compact(pr["contribution_margin"]),
            f"<span class='{cm_cls}'>{fmt_inr(pr['cm_per_order'], 2)}/ord</span> | Δ: {fmt_inr_compact(result['delta_cm'])}",
        )

    r2 = st.columns(4)
    with r2[0]:
        metric_card(
            f"{tag_prefix}CM / Order",
            fmt_inr(pr["cm_per_order"], 2),
            f"Baseline: {fmt_inr(b['cm_per_order'], 2)} ({result['delta_cm_per_order']:+,.2f})",
        )
    with r2[1]:
        metric_card(
            "On-Time Delivery %",
            f"{pr['on_time_pct']:.2f}%",
            "Historical slice reference" if is_hypo else "Delivered within promised SLA",
        )
    with r2[2]:
        metric_card(
            pr.get("repeat_metric_label", "Active-Window Repeat Rate"),
            f"{pr['repeat_rate_pct']:.2f}%",
            f"{b['repeat_customers']:,} / {b['active_customers']:,} users (2+ orders)" if b["active_customers"] else "N/A",
        )
    with r2[3]:
        metric_card(
            "Refund Rate (% GMV)",
            f"{pr['refund_rate_pct']:.2f}%",
            f"Baseline refunds: {fmt_inr_compact(b['refunds'])}",
        )

    # Understand These Results — hidden until user clicks "Explain Results" / "Know More"
    section_heading("Understand These Results")
    explain_state_key = f"{state_prefix}_explain_open"
    if explain_state_key not in st.session_state:
        st.session_state[explain_state_key] = False

    ec1, ec2, _ = st.columns([1.4, 1.4, 3.2])
    with ec1:
        btn_label = "Hide Explanation" if st.session_state[explain_state_key] else "Explain Results"
        if st.button(btn_label, key=f"{state_prefix}_explain_btn", width="stretch", type="secondary"):
            st.session_state[explain_state_key] = not st.session_state[explain_state_key]
            st.rerun()
    with ec2:
        if not st.session_state[explain_state_key]:
            if st.button("Know More", key=f"{state_prefix}_knowmore_btn", width="stretch"):
                st.session_state[explain_state_key] = True
                st.rerun()

    if st.session_state[explain_state_key]:
        actions_html = "".join(f"<li>{a}</li>" for a in explanation["next_actions"])
        st.markdown(
            f"""
            <div class="note-panel {'pos' if pr['contribution_margin'] >= 0 else 'neg'}">
                <strong>{explanation['headline']}</strong><br><br>
                <strong>1. What this result means:</strong> {explanation['what_it_means']}<br>
                <strong>2. How it was calculated:</strong> {explanation['how_calculated']}<br>
                <strong>3. Dataset fields used:</strong> {explanation['dataset_fields_used']}<br>
                <strong>4. Why the result changed:</strong> {explanation['why_changed']}<br>
                <strong>5. Comparison against baseline:</strong> {explanation['baseline_comparison']}<br>
                <strong>6. Business impact for Zippto:</strong> {explanation['business_impact']}<br>
                <strong>7. What management should consider next:</strong>
                <ul style="margin: 0.25rem 0 0.4rem 1.2rem;">{actions_html}</ul>
                <strong>8. Assumptions, limitations &amp; uncertainty:</strong> {explanation['assumptions_and_limitations']}
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Expandable 8-Part Audit Explanations for Every Core Metric
    eight_exp = build_eight_metric_explanations(result)
    with st.expander("Explain Any Metric in Detail (Definition, Formula, Filters, Source, Breakdown & Action)", expanded=False):
        sel_audit_m = st.selectbox(
            "Select Metric to Audit",
            options=list(eight_exp.keys()),
            key=f"{state_prefix}_audit_metric_sel",
        )
        em = eight_exp[sel_audit_m]
        st.markdown(
            f"""
            <div class="note-panel">
                <strong>{sel_audit_m} — Actual / Calculated Value: {em['actual_value']}</strong><br><br>
                <strong>Definition:</strong> {em['definition']}<br>
                <strong>Formula:</strong> <code>{em['formula']}</code><br>
                <strong>Selected Filters:</strong> {em['selected_filters']}<br>
                <strong>Source Data:</strong> {em['source_data']}<br>
                <strong>Calculation Breakdown:</strong> {em['calculation_breakdown']}<br>
                <strong>Business Interpretation:</strong> {em['business_interpretation']}<br>
                <strong>Suggested Management Action:</strong> {em['management_action']}
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Charts: Baseline vs Scenario & Driver Attribution Waterfall
    col1, col2 = st.columns(2)
    with col1:
        bar_lbl = "Hypothetical Scenario" if is_hypo else "Selected Slice Actuals"
        fig_cmp = go.Figure(
            go.Bar(
                x=["Historical Baseline", bar_lbl] if is_hypo else ["Net Revenue", "Total Costs", "Contribution Margin"],
                y=(
                    [b["contribution_margin"], pr["contribution_margin"]]
                    if is_hypo
                    else [pr["net_revenue"], pr["total_operating_costs"], pr["contribution_margin"]]
                ),
                marker_color=(
                    [t["text_muted"], t["positive"] if pr["contribution_margin"] >= 0 else t["negative"]]
                    if is_hypo
                    else [t["accent"], t["warning"], t["positive"] if pr["contribution_margin"] >= 0 else t["negative"]]
                ),
                text=(
                    [fmt_inr(b["contribution_margin"], 0), fmt_inr(pr["contribution_margin"], 0)]
                    if is_hypo
                    else [fmt_inr(pr["net_revenue"], 0), fmt_inr(pr["total_operating_costs"], 0), fmt_inr(pr["contribution_margin"], 0)]
                ),
                textposition="auto",
            )
        )
        fig_cmp.add_hline(y=0, line_dash="dot", line_color=t["negative"])
        fig_cmp.update_layout(
            title=("Contribution Margin: Baseline vs Scenario (₹)" if is_hypo else "Revenue, Costs & Contribution Margin (₹)"),
            yaxis_title="INR (₹)",
        )
        render_plotly_with_export(fig_cmp, t, f"{state_prefix}_cmp_chart", 330)

    with col2:
        if is_hypo:
            bridge = result["driver_bridge"]
            fig_wf = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=["absolute"] + ["relative"] * len(bridge) + ["total"],
                    x=["Baseline<br>CM"] + [d["driver"].replace(" ", "<br>", 1) for d in bridge] + ["Scenario<br>CM"],
                    y=[b["contribution_margin"]] + [d["impact_inr"] for d in bridge] + [0],
                    text=[fmt_inr(b["contribution_margin"], 0)] + [f"{d['impact_inr']:+,.0f}" for d in bridge] + [fmt_inr(pr["contribution_margin"], 0)],
                    textposition="outside",
                    increasing={"marker": {"color": t["positive"]}},
                    decreasing={"marker": {"color": t["negative"]}},
                    totals={"marker": {"color": t["accent"]}},
                )
            )
            fig_wf.update_layout(title="Exact Driver Bridge: Baseline CM to Scenario CM (₹)", yaxis_title="INR (₹)")
            render_plotly_with_export(fig_wf, t, f"{state_prefix}_bridge", 330)
        else:
            fig_costs = go.Figure(
                go.Bar(
                    x=["Rider Cost", "Packaging Cost", "Store Fixed Cost"],
                    y=[pr["rider_cost"], pr["packaging_cost"], pr["store_cost"]],
                    marker_color=[t["accent"], t["day"], t["negative"]],
                    text=[fmt_inr_compact(pr["rider_cost"]), fmt_inr_compact(pr["packaging_cost"]), fmt_inr_compact(pr["store_cost"])],
                    textposition="outside",
                )
            )
            fig_costs.update_layout(title="Operating Cost Breakdown (Actuals)", yaxis_title="INR (₹)")
            render_plotly_with_export(fig_costs, t, f"{state_prefix}_costs", 330)

    # Interactive Exploration Tabs (kept compact & expandable)
    comp_df = build_scenario_comparison_df(result)
    with st.expander("Explore Breakdown: Comparison Table, Individual Metrics, SQL & Supporting Data", expanded=False):
        tab_list = ["Baseline vs Scenario Table", "Individual Metric Breakdown", "Supporting City Data", "SQL Query Used"]
        if show_saved_comparisons:
            tab_list.append("Saved Scenario Comparison")
        tabs = st.tabs(tab_list)

        with tabs[0]:
            st.dataframe(comp_df, width="stretch", hide_index=True)

        with tabs[1]:
            sel_m = st.selectbox(
                "Expand Calculation for Metric",
                options=["Contribution Margin", "Net Revenue", "Total Operating Costs", "Rider Cost", "Night Store Fixed Cost"],
                key=f"{state_prefix}_metric_brk",
            )
            if sel_m == "Contribution Margin":
                st.markdown(f"`₹{pr['net_revenue']:,.2f}` (Net Rev) − `₹{pr['total_operating_costs']:,.2f}` (Op Costs) = **`₹{pr['contribution_margin']:,.2f}`** (`₹{pr['cm_per_order']:,.2f}`/order).")
            elif sel_m == "Net Revenue":
                st.markdown(f"`0.22 × (₹{pr['net_gmv']:,.2f} Net GMV − ₹{pr['discounts']:,.2f} Discounts) + ₹{pr['delivery_fees']:,.2f} Delivery Fees` = **`₹{pr['net_revenue']:,.2f}`**.")
            elif sel_m == "Total Operating Costs":
                st.markdown(f"`₹{pr['rider_cost']:,.2f}` (Rider) + `₹{pr['packaging_cost']:,.2f}` (Pack) + `₹{pr['store_cost']:,.2f}` (Store Fixed) = **`₹{pr['total_operating_costs']:,.2f}`**.")
            elif sel_m == "Rider Cost":
                st.markdown(f"`{pr['orders']:,}` orders × `₹{pr['avg_rider_cost']:,.2f}/order` = **`₹{pr['rider_cost']:,.2f}`**.")
            else:
                st.markdown(f"`{pr['stores_open']}` stores × `{b['operating_nights']}` nights × `₹{pr['store_cost_rate']:,.0f}/night` × `{b['effective_hr_factor']:.2f}` hour factor = **`₹{pr['store_cost']:,.2f}`**.")

        with tabs[2]:
            st.dataframe(result["city_comparison"], width="stretch", hide_index=True)

        with tabs[3]:
            st.code(result["sql_used"], language="sql")

        if show_saved_comparisons:
            with tabs[4]:
                saved = st.session_state.get(f"{state_prefix}_saved_scenarios", [])
                if not saved:
                    st.caption("No saved scenarios yet. Click **Save Scenario to Compare** below after running a scenario.")
                else:
                    st.dataframe(saved, width="stretch", hide_index=True)

    # Exports
    ex1, ex2, ex3 = st.columns([1.3, 1.3, 3.4])
    with ex1:
        st.download_button(
            "Export Results (CSV)",
            comp_df.to_csv(index=False).encode("utf-8"),
            f"zippto_{state_prefix}_run_{run_no}.csv",
            "text/csv",
            key=f"{state_prefix}_csv_dl",
            width="stretch",
        )
    with ex2:
        pdf_bytes = build_scenario_pdf_bytes(result, explanation)
        st.download_button(
            "Export Results (PDF)",
            pdf_bytes,
            f"zippto_{state_prefix}_run_{run_no}.pdf",
            "application/pdf",
            key=f"{state_prefix}_pdf_dl",
            width="stretch",
        )
