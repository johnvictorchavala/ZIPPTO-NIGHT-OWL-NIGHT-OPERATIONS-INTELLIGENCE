"""Page 7: Data Quality, Cleaning Pipeline, and Automated Validation Scorecard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.widgets import metric_card, note_panel, render_plotly_with_export, section_heading
from src.metrics import GlobalFilter


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    funnel = bundle["funnel"]
    dq = bundle["data_quality"]
    rn = dq["raw_nulls"]
    scorecard = dq["validation_scorecard"]

    section_heading("Data Quality Audit & Cleaning Summary")
    c = st.columns(4)
    with c[0]:
        metric_card("Raw Order Rows", f"{funnel['raw_rows']:,}", "orders.csv (15 columns)")
    with c[1]:
        metric_card("Duplicates Removed", f"{rn['duplicate_order_id_rows']:,}", "1,133 exact + 2,569 cross-system")
    with c[2]:
        metric_card("Raw UTC Rows", f"{rn['utc_timestamp_rows']:,}", "100% legacy_pos shifted +05:30 IST")
    with c[3]:
        metric_card("Cleaned Delivered Orders", f"{funnel['delivered_clean_all_16w']:,}", f"{funnel['delivered_since_launch']:,} since 28 Sep")

    col1, col2 = st.columns(2)
    with col1:
        fig_f = go.Figure(
            go.Funnel(
                y=["Raw Rows", "After order_id Dedup", "After Test Removal", "Unique Non-Test Delivered", "Since 28 Sep Launch"],
                x=[funnel["raw_rows"], funnel["after_dedup"], funnel["non_test_unique"], funnel["delivered_clean_all_16w"], funnel["delivered_since_launch"]],
                textinfo="value+percent initial",
                marker={"color": [t["day"], t["accent"], t["night"], t["positive"], t["accent"]]},
            )
        )
        fig_f.update_layout(title="Cleaning Funnel: Raw to Analysis-Ready Orders")
        render_plotly_with_export(fig_f, t, "dq_funnel", 360)

    with col2:
        cv_df = pd.DataFrame(dq["raw_city_variants"])
        fig_c = px.bar(
            cv_df, x="row_count", y="raw_city", orientation="h",
            color_discrete_sequence=[t["accent"]],
            title="13 Raw City Spellings Normalized to 4 Canonical Cities",
            labels={"row_count": "Raw Rows", "raw_city": "Raw City"},
        )
        fig_c.update_layout(yaxis={"categoryorder": "total ascending"})
        render_plotly_with_export(fig_c, t, "dq_cities", 360)

    section_heading("Automated Validation Scorecard")
    sc_df = pd.DataFrame(scorecard)
    sc_df["Status"] = sc_df["passed"].map({True: "PASS", False: "FAIL"})
    st.dataframe(sc_df[["check_id", "check_name", "expected", "observed", "Status"]], width="stretch", hide_index=True)

    section_heading("Before vs After Cleaning Matrix")
    ba_df = pd.DataFrame([
        {"Check": "Row Count", "Before": f"{funnel['raw_rows']:,} raw rows", "After": f"{funnel['delivered_clean_all_16w']:,} delivered (+10,005 linked refunds)", "Rule": "Deduped, filtered test & cancelled, linked -R refunds"},
        {"Check": "Duplicate order_ids", "Before": f"{rn['duplicate_order_id_rows']:,} excess rows", "After": "0 duplicates", "Rule": "Normalized TZ & city first; 0 field conflicts across duplicates"},
        {"Check": "QA Test Orders", "Before": f"{rn['test_order_rows']:,} raw rows (C_TEST_QA)", "After": "0 test rows", "Rule": "Excluded is_test = TRUE"},
        {"Check": "Timestamps", "Before": "102,224 UTC (...Z) + 238,025 IST", "After": "100% IST (2026-08-03 06:00 to 2026-11-22 23:59)", "Rule": "Converted UTC +330 minutes to IST"},
        {"Check": "Missing Values", "Before": f"promo_code: {rn['null_promo_code']:,}; delivered_minutes: {rn['null_delivered_minutes']:,}", "After": "0 nulls in delivered_minutes for DELIVERED", "Rule": "Missing durations occurred strictly on CANCELLED/REFUNDED rows"},
    ])
    st.dataframe(ba_df, width="stretch", hide_index=True)

    note_panel(
        "Critical Finding: Refund Timestamp Offset (+6 Hours)",
        "All 10,005 refund rows carry timestamps exactly 6 hours after their parent order. Joining refunds by <code>REPLACE(order_id, '-R', '')</code> prevented <strong>4,303 Night/Day misclassifications</strong> and <strong>33 pre/post-launch misclassifications</strong>.",
        tone="accent",
    )
