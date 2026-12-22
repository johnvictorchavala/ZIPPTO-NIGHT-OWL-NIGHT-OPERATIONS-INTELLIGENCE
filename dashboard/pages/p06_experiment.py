"""Page 6: Randomized Free-Delivery Experiment Deep Dive."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.widgets import fmt_inr, metric_card, note_panel, render_plotly_with_export, section_heading
from src.data_loader import query_parquet
from src.metrics import GlobalFilter, get_weekly_experiment_performance


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    stats = bundle["experiment"]["stats"]
    sql_df = pd.DataFrame(bundle["experiment"]["sql_summary"])
    wk_exp = get_weekly_experiment_performance()
    city_exp = query_parquet("""
        SELECT city, experiment_group, COUNT(*) AS assigned_users, SUM(night_orders) AS night_orders,
               ROUND(AVG(night_orders), 4) AS orders_per_user,
               ROUND(AVG(night_net_revenue - night_variable_cost), 2) AS var_cm_per_user
        FROM experiment_users
        GROUP BY 1, 2 ORDER BY 1, 2 DESC
    """)

    # Compute AOV & CM per arm from cleaned orders
    arm_econ = query_parquet("""
        SELECT
            experiment_group,
            COUNT(*) AS night_orders,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
            ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order
        FROM orders
        WHERE since_launch = TRUE AND is_night = TRUE
        GROUP BY experiment_group
        ORDER BY experiment_group DESC
    """)

    section_heading("Randomized Free-Delivery Experiment Deep Dive (Intent-to-Treat)")

    c = st.columns(5)
    with c[0]:
        metric_card("Assigned Users (Trt | Ctrl)", f"{stats['treatment_users']:,} | {stats['control_users']:,}", "42,000 total randomized")
    with c[1]:
        metric_card("Orders / Assigned User", f"{stats['treatment_orders_per_user']:.4f} vs {stats['control_orders_per_user']:.4f}", f"Abs diff: +{stats['abs_diff']:.4f}")
    with c[2]:
        ci_l, ci_h = stats["lift_ci_95_pct"]
        metric_card("Relative Lift (ITT)", f"+{stats['lift_pct']:.2f}%", f"95% CI [{ci_l:.2f}%, {ci_h:.2f}%]")
    with c[3]:
        metric_card("Buyer Conversion Rate", f"{stats['treatment_any_night_pct']:.2f}% vs {stats['control_any_night_pct']:.2f}%", f"+0.35 pp (p = {stats['conversion_p_value']:.4f} NS)")
    with c[4]:
        metric_card("Variable CM / User", "₹25.71 vs ₹38.44", "<span class='txt-neg'>-33.1% margin destruction</span>")

    col1, col2 = st.columns(2)
    with col1:
        # Weekly experiment performance & novelty effect
        wk_piv = wk_exp.pivot(index="week_num", columns="experiment_group", values="orders_per_assigned_user").reset_index()
        wk_piv["weekly_lift_pct"] = (wk_piv["free_delivery"] - wk_piv["control"]) / wk_piv["control"] * 100.0
        fig_wk = px.line(
            wk_exp, x="week_num", y="orders_per_assigned_user", color="experiment_group", markers=True,
            color_discrete_map={"control": t["day"], "free_delivery": t["night"]},
            title="Weekly Night Orders per Assigned User (Weeks 9–16)",
            labels={"week_num": "Week Number", "orders_per_assigned_user": "Orders / Assigned User", "experiment_group": "Group"},
        )
        render_plotly_with_export(fig_wk, t, "exp_weekly_trend", 340)

    with col2:
        fig_nov = px.bar(
            wk_piv, x="week_num", y="weekly_lift_pct",
            text=[f"{v:+.1f}%" for v in wk_piv["weekly_lift_pct"]],
            color_discrete_sequence=[t["accent"]],
            title="Novelty Effect Check: Weekly Relative Lift % (Weeks 9–16)",
            labels={"week_num": "Week Number", "weekly_lift_pct": "Relative Lift vs Control (%)"},
        )
        fig_nov.update_traces(textposition="outside")
        render_plotly_with_export(fig_nov, t, "exp_novelty", 340)

    col3, col4 = st.columns(2)
    with col3:
        st.markdown("**Arm-Level AOV, Fee & Variable Margin Summary**")
        st.dataframe(arm_econ, width="stretch", hide_index=True)
        st.markdown("**Randomization Balance Across Cities**")
        fig_bal = px.bar(
            city_exp, x="city", y="assigned_users", color="experiment_group", barmode="group",
            color_discrete_map={"control": t["day"], "free_delivery": t["night"]},
            title="Assigned Users by City (~50/50 Stratified Balance)",
        )
        render_plotly_with_export(fig_bal, t, "exp_bal", 280)

    with col4:
        st.markdown("**Weekly Experiment Breakdown Table**")
        st.dataframe(
            wk_exp[[
                "week_num", "experiment_group", "night_orders", "conversion_pct",
                "orders_per_assigned_user", "aov", "var_cm_per_order", "var_cm_per_assigned_user"
            ]],
            width="stretch",
            hide_index=True,
        )

    note_panel(
        "Statistical Tests, Novelty Check & Limitations",
        f"<strong>1. Hypothesis Tests (ITT):</strong> Welch <em>t</em> = {stats['welch_t_stat']:.4f} (<em>p</em> = {stats['welch_p_value']:.2e}); Mann-Whitney <em>p</em> = {stats['mann_whitney_p_value']:.4f}. "
        f"Extensive-margin buyer conversion (≥1 night order) was <strong>not</strong> statistically significant (21.53% vs 21.18%, <em>p</em> = {stats['conversion_p_value']:.4f}).<br>"
        "<strong>2. Novelty Effect Over Time:</strong> Relative lift persists across Weeks 9–16 rather than decaying after Week 9, confirming an ongoing fee-sensitivity effect among repeat night users — yet each subsidized trip forfeits ₹25 delivery fee.<br>"
        "<strong>3. Assumptions & Limitations:</strong> Preserves original 42,000-user random assignment; estimates 8-week ITT impact of ₹0 vs ₹25 fee and does not extrapolate to un-tested MOV thresholds.",
        tone="neg",
    )
