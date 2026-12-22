"""Page 5: Customer Behaviour Intelligence — Retention, Weekly Cohorts & Daytime Cross-Shopping."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.widgets import fmt_inr, metric_card, note_panel, render_plotly_with_export, render_smart_empty_state, section_heading
from src.metrics import (
    GlobalFilter,
    fit_night_repeat_driver_model,
    get_night_user_daytime_comparison,
    get_retention_details,
    get_weekly_night_cohorts,
)


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Night Customer Retention & Repeat Behaviour")
    ret = get_retention_details(gf)
    s = ret["summary"]

    if int(s["night_customers"]) == 0:
        render_smart_empty_state(gf, "night customer retention records")
        return

    c = st.columns(5)
    with c[0]:
        metric_card("Night Customers (≥1)", f"{int(s['night_customers']):,}", "Active night buyers")
    with c[1]:
        metric_card("First-Time (1 Order)", f"{int(s['one_time_customers']):,}", f"AOV: {fmt_inr(float(s['onetime_aov'] or 0), 2)}")
    with c[2]:
        metric_card("Repeat Buyers (2+)", f"{int(s['repeat_customers']):,}", f"AOV: {fmt_inr(float(s['repeat_aov'] or 0), 2)}")
    with c[3]:
        metric_card("Night Repeat Rate", f"{s['repeat_rate_pct']:.2f}%", f"Avg {s['avg_orders_per_customer']:.2f} orders / buyer")
    with c[4]:
        metric_card("Max Night Orders / User", f"{int(s['max_orders'])}", "High-frequency tail")

    col1, col2 = st.columns(2)
    with col1:
        dist_df = {
            "Segment": ["Repeat (2+ Orders)", "One-Time (1 Order)"],
            "Customers": [int(s["repeat_customers"]), int(s["one_time_customers"])],
        }
        fig_p = px.pie(
            dist_df, values="Customers", names="Segment", hole=0.55,
            color="Segment", color_discrete_map={"Repeat (2+ Orders)": t["positive"], "One-Time (1 Order)": t["warning"]},
            title="First-Time vs Repeat Night Customers",
        )
        fig_p.update_traces(textinfo="percent+value")
        render_plotly_with_export(fig_p, t, "ret_pie", 330)

    with col2:
        fig_h = px.bar(
            ret["histogram"], x="night_orders", y="customers",
            color_discrete_sequence=[t["accent"]],
            title="Customer Ordering Frequency Distribution (Night)",
            labels={"night_orders": "Night Orders Placed", "customers": "Customers"},
        )
        render_plotly_with_export(fig_h, t, "ret_hist", 330)

    # Weekly Customer Cohorts
    section_heading("Weekly Customer Retention Cohorts (Weeks 9–16)")
    cohort_df = get_weekly_night_cohorts(gf)
    if not cohort_df.empty:
        piv = cohort_df.pivot(index="cohort_week", columns="week_offset", values="retention_pct")
        piv.index = [f"Week {int(w)}" for w in piv.index]
        piv.columns = [f"Wk +{int(o)}" for o in piv.columns]
        text_m = [[f"{v:.1f}%" if pd.notna(v) else "" for v in row] for row in piv.to_numpy()] if (pd := __import__("pandas")) else []
        fig_coh = go.Figure(
            data=go.Heatmap(
                z=piv.to_numpy(), x=list(piv.columns), y=list(piv.index),
                text=text_m, texttemplate="%{text}", colorscale="Blues",
                hovertemplate="Cohort: %{y}<br>Offset: %{x}<br>Active %: %{text}<extra></extra>",
            )
        )
        fig_coh.update_layout(title="Weekly Night Customer Cohort Retention Matrix (% Active by Week Offset)", yaxis={"autorange": "reversed"})
        render_plotly_with_export(fig_coh, t, "ret_cohorts", 340)

    # Bonus Analysis: Night-user daytime ordering behaviour vs Day-only comparison group
    section_heading("Cross-Window Behaviour: Night Buyers' Daytime Orders vs Day-Only Buyers")
    day_cmp = get_night_user_daytime_comparison(gf)
    if not day_cmp["summary"].empty:
        st.dataframe(
            day_cmp["summary"][[
                "cohort_group", "customers", "day_orders", "avg_day_orders_per_user",
                "day_aov", "day_ontime_pct", "day_refund_rate_pct"
            ]].style.format({
                "customers": "{:,}",
                "day_orders": "{:,}",
                "avg_day_orders_per_user": "{:.2f}",
                "day_aov": "₹{:,.2f}",
                "day_ontime_pct": "{:.2f}%",
                "day_refund_rate_pct": "{:.2f}%",
            }),
            width="stretch",
            hide_index=True,
        )
        note_panel(
            "Comparison Methodology & Non-Causal Interpretation",
            f"We compare daytime orders (06:00–23:59 IST) from <strong>Night Buyers</strong> (users with ≥1 night order since launch) against <strong>Day-Only Buyers</strong> "
            f"(users with 0 night orders). Welch t-test on daytime order frequency: <em>p</em> = {day_cmp['p_value_orders']:.2e}; daytime AOV: <em>p</em> = {day_cmp['p_value_aov']:.3f}.<br>"
            "<strong>Causal Caution:</strong> Because users self-select into night ordering, any difference reflects customer-segment correlation (e.g., higher-engagement multi-window shoppers), <em>not</em> a causal halo effect from launching Night Owl.",
            tone="accent",
        )

    section_heading("Logistic Regression Driver Check (Scikit-Learn)")
    st.dataframe(fit_night_repeat_driver_model(), width="stretch", hide_index=True)
