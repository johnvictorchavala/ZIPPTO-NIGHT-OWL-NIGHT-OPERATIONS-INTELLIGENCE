"""Page 4: Profitability and Cost Analysis with transparent accounting & zero-order store-nights."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.widgets import fmt_inr, fmt_inr_compact, metric_card, note_panel, render_plotly_with_export, render_smart_empty_state, section_heading
from src.metrics import GlobalFilter, get_filtered_city_metrics, get_filtered_night_day_metrics, get_store_level_performance


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    nd_df = get_filtered_night_day_metrics(gf)
    city_df = get_filtered_city_metrics(gf)
    store_df = get_store_level_performance(gf)
    audit = bundle["store_night_audit"]
    sens = {r["segment"]: r["cm_per_order_full_writeoff"] for r in bundle["refund_analysis"]["sensitivity_full_writeoff"]}

    section_heading("Unit Economics & Profitability Structure (Since Launch)")

    if nd_df.empty:
        render_smart_empty_state(gf, "profitability records")
        return

    night_r = nd_df[nd_df["is_night"] == True]
    day_r = nd_df[nd_df["is_night"] == False]

    if gf.experiment_group != "All" or gf.customer_segment != "All":
        note_panel(
            "Fixed Night Store Cost Scope Notice",
            f"Filtering by <strong>Experiment = {gf.experiment_group}</strong> or <strong>Customer = {gf.customer_segment}</strong> keeps 100% of dark-store fixed overhead charged to Night. "
            "Compare <strong>Variable CM/order</strong> (excl. fixed store cost) alongside fully-loaded CM/order below.",
            tone="warn",
        )

    if not night_r.empty:
        nr = night_r.iloc[0]
        n_ord = int(nr["orders"])
        avg_rider = float(nr["rider_cost"]) / n_ord if n_ord else 0.0
        avg_pack = float(nr["packaging_cost"]) / n_ord if n_ord else 0.0
        n_sn = int(nr["store_nights"])
        eff_rate = float(nr["night_store_cost"]) / n_sn if n_sn else 0.0
        var_cm_ord = (float(nr["net_revenue"]) - float(nr["rider_cost"]) - float(nr["packaging_cost"])) / n_ord if n_ord else 0.0
        prorated_lbl = " (50% prorated for 2-hr band)" if gf.hour_band in ("00:00–01:59 (Early Night)", "02:00–03:59 (Late Night)") else ""
        cols = st.columns(4)
        with cols[0]:
            metric_card("Night Net Revenue", fmt_inr_compact(nr["net_revenue"]), f"{fmt_inr(nr['net_revenue']/n_ord, 2)} / order")
        with cols[1]:
            metric_card("Rider + Packaging Cost", fmt_inr_compact(nr["rider_cost"] + nr["packaging_cost"]), f"{fmt_inr(avg_rider, 2)} rider + {fmt_inr(avg_pack, 2)} pack / ord")
        with cols[2]:
            metric_card("Night Store Operating Cost", fmt_inr_compact(nr["night_store_cost"]), f"{n_sn:,} store-nights × {fmt_inr(eff_rate, 0)}{prorated_lbl}")
        with cols[3]:
            metric_card("Night Contribution Margin", fmt_inr_compact(nr["contribution_margin"]), f"{fmt_inr(nr['cm_per_order'], 2)}/ord (Var: {fmt_inr(var_cm_ord, 2)}/ord)")

        # Waterfall chart
        n_margin_goods = 0.22 * (float(nr["net_gmv"]) - float(nr["discounts"])) / n_ord
        n_del = float(nr["delivery_fees"]) / n_ord
        n_rider = -float(nr["rider_cost"]) / n_ord
        n_pack = -float(nr["packaging_cost"]) / n_ord
        n_store = -float(nr["night_store_cost"]) / n_ord
        n_cm = float(nr["cm_per_order"])

        fig_wf = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=["relative", "relative", "total", "relative", "relative", "relative", "total"],
                x=["22% Goods Margin<br>(Net GMV - Disc)", "Avg Delivery<br>Fee", "Net Revenue<br>/ Order", "Rider<br>Cost", "Packaging<br>Cost", "Night Store<br>Fixed Cost", "Night CM<br>/ Order"],
                y=[n_margin_goods, n_del, 0, n_rider, n_pack, n_store, 0],
                text=[fmt_inr(n_margin_goods, 2), f"+{fmt_inr(n_del, 2)}", fmt_inr(n_margin_goods + n_del, 2), fmt_inr(n_rider, 2), fmt_inr(n_pack, 2), fmt_inr(n_store, 2), fmt_inr(n_cm, 2)],
                textposition="outside",
                increasing={"marker": {"color": t["positive"]}},
                decreasing={"marker": {"color": t["negative"]}},
                totals={"marker": {"color": t["accent"]}},
            )
        )
        fig_wf.update_layout(title="Per-Order Night Contribution Margin Waterfall (INR)", yaxis_title="INR (₹)")
        render_plotly_with_export(fig_wf, t, "prof_waterfall", 380)

    # Cost Breakdown & City/Store views
    c1, c2 = st.columns(2)
    with c1:
        if not city_df.empty:
            night_cities = city_df[city_df["is_night"] == True]
            if not night_cities.empty:
                cost_melt = night_cities.melt(
                    id_vars="city",
                    value_vars=["rider_cost", "packaging_cost", "night_store_cost"],
                    var_name="Cost Component",
                    value_name="Amount (₹)",
                )
                fig_cb = px.bar(
                    cost_melt, x="city", y="Amount (₹)", color="Cost Component",
                    color_discrete_map={"rider_cost": t["accent"], "packaging_cost": t["day"], "night_store_cost": t["negative"]},
                    title="Night Cost Breakdown by City",
                )
                render_plotly_with_export(fig_cb, t, "prof_city_cost", 340)
    with c2:
        if not store_df.empty:
            fig_st = px.bar(
                store_df, x="store_id", y="cm_per_order", color="city",
                title="Store-Level Night Contribution Margin / Order",
                labels={"store_id": "Store", "cm_per_order": "CM / Order (₹)"},
            )
            fig_st.add_hline(y=0, line_dash="dot", line_color=t["negative"])
            render_plotly_with_export(fig_st, t, "prof_store_cm", 340)

    section_heading("Transparent Methodology, Denominator & Refund Sensitivity")
    note_panel(
        "Financial Definition & Zero-Order Store-Night Accounting",
        f"<strong>Net Revenue:</strong> <code>0.22 × (Net GMV − Discount) + Delivery Fee</code>, where <code>Net GMV = Gross GMV − Linked Refunds</code>. Discounts and refunds are never subtracted twice.<br>"
        f"<strong>Store-Night Cost Grid:</strong> Cross-joins all <strong>16 night-enabled stores</strong> across all <strong>56 calendar nights</strong> since 28 Sep 2026 ({int(audit['total_night_enabled_store_nights'])} store-nights = ₹20,60,800). Zero-order store-nights observed in full dataset = {int(audit['zero_order_store_nights'])}, and filtered views preserve fixed costs via the calendar grid.<br>"
        f"<strong>Denominator for CM / Order:</strong> Total segment Contribution Margin divided by cleaned DELIVERED orders in that segment.<br>"
        f"<strong>Refund Sensitivity [Official Full Post-Launch Reference — 100% Cash Write-Off Model]:</strong> Subtracting 100% of refunded cash directly from net revenue (unfiltered baseline) yields Night CM/order = <strong>{fmt_inr(sens['Night'], 2)}</strong> and Day CM/order = <strong>+{fmt_inr(sens['Day'], 2)}</strong>.",
        tone="accent",
    )
