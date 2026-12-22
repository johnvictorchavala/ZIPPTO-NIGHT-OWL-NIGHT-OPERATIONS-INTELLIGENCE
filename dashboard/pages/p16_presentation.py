"""Page 16: Executive Presentation Mode with Next/Previous Slide Navigation & PDF Export."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.widgets import fmt_inr, fmt_inr_compact, metric_card, note_panel, render_plotly_with_export, section_heading
from src.config import REPORTS_DIR
from src.metrics import GlobalFilter
from src.report_generator import generate_pdf_report


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    q12 = bundle["questions_12"]
    night = [r for r in bundle["night_vs_day"] if r["is_night"]][0]
    day = [r for r in bundle["night_vs_day"] if not r["is_night"]][0]
    exp = bundle["experiment"]["stats"]

    section_heading("Executive Presentation Mode (CFO Board Deck)")

    slides = [
        "1. Executive Summary",
        "2. Core KPIs Since Launch",
        "3. Financial Performance (Night vs Day)",
        "4. City Comparisons",
        "5. Experiment Results",
        "6. Key Risks & Final Recommendation",
    ]

    if "pres_slide_idx" not in st.session_state:
        st.session_state.pres_slide_idx = 0

    nav1, nav2, nav3, nav4 = st.columns([1, 2.5, 1, 1.5])
    with nav1:
        if st.button("Previous", disabled=(st.session_state.pres_slide_idx == 0), width="stretch", key="pres_prev"):
            st.session_state.pres_slide_idx -= 1
            st.rerun()
    with nav2:
        sel = st.selectbox("Slide", options=slides, index=st.session_state.pres_slide_idx, label_visibility="collapsed", key="pres_sel")
        st.session_state.pres_slide_idx = slides.index(sel)
    with nav3:
        if st.button("Next", disabled=(st.session_state.pres_slide_idx == len(slides) - 1), width="stretch", key="pres_next"):
            st.session_state.pres_slide_idx += 1
            st.rerun()
    with nav4:
        pdf_path = REPORTS_DIR / "final_report.pdf"
        pdf_bytes = pdf_path.read_bytes() if pdf_path.exists() else generate_pdf_report(bundle)
        st.download_button("Export Full Report (PDF)", pdf_bytes, "zippto_night_owl_cfo_report.pdf", "application/pdf", width="stretch")

    idx = st.session_state.pres_slide_idx
    st.markdown(f"### Slide {idx + 1} of {len(slides)}: {slides[idx].split('. ', 1)[1]}")

    if idx == 0:
        note_panel(
            "Board Verdict: MODIFY — Fix Unit Economics Without Destroying Habitual Demand",
            "Over 8 weeks since launching midnight-to-4 AM delivery (28 Sep 2026), Zippto fulfilled <strong>29,343 night orders</strong> (16.89% share) with an "
            "<strong>85.72% customer repeat rate</strong> and <strong>80.31% on-time delivery</strong>. However, night orders currently lose <strong>-₹24.36/order</strong> "
            "(-₹7,14,893 total) due to ₹0 free-delivery subsidies, ₹58 night rider payouts, and underutilized dark stores in Hyderabad and Gurugram.",
            tone="accent",
        )
    elif idx == 1:
        c = st.columns(4)
        with c[0]:
            metric_card("Cleaned Delivered (16 Wks)", f"{q12['q1_delivered_orders']:,}", "340,249 raw audited")
        with c[1]:
            metric_card("Night Order Share", f"{q12['q3_night_share_pct']:.2f}%", "29,343 night orders")
        with c[2]:
            metric_card("Night vs Day CM / Order", f"{fmt_inr(night['contribution_margin_per_order'], 2)} vs +{fmt_inr(day['contribution_margin_per_order'], 2)}", "Includes 896 store-nights")
        with c[3]:
            metric_card("Night Repeat Rate", f"{q12['q8_night_repeat_rate_pct']:.2f}%", "7,687 / 8,968 customers")
    elif idx == 2:
        df_fin = pd.DataFrame([
            {"Segment": "Night", "Net Revenue": night["total_net_revenue"], "Total Costs": night["total_rider_cost"] + night["total_packaging_cost"] + night["total_night_store_cost"], "Contribution Margin": night["contribution_margin"]},
            {"Segment": "Day", "Net Revenue": day["total_net_revenue"], "Total Costs": day["total_rider_cost"] + day["total_packaging_cost"], "Contribution Margin": day["contribution_margin"]},
        ])
        fig = px.bar(df_fin, x="Segment", y=["Net Revenue", "Total Costs", "Contribution Margin"], barmode="group", title="Night vs Day P&L Comparison (₹)")
        render_plotly_with_export(fig, t, "pres_fin", 360)
    elif idx == 3:
        cm_df = pd.DataFrame(q12["q7_city_night_cm"])
        fig = px.bar(cm_df, x="city", y="night_cm_per_order", text=[fmt_inr(v, 2) for v in cm_df["night_cm_per_order"]], color_discrete_sequence=[t["negative"]], title="Night Contribution Margin / Order by City")
        fig.update_traces(textposition="outside")
        render_plotly_with_export(fig, t, "pres_city", 360)
    elif idx == 4:
        note_panel(
            "RCT Findings (42,000 Assigned Users, ITT)",
            f"Free delivery lifted night orders/user by <strong>+{exp['lift_pct']:.2f}%</strong> (0.7467 vs 0.6501, 95% CI [{exp['lift_ci_95_pct'][0]:.2f}%, {exp['lift_ci_95_pct'][1]:.2f}%], p = {exp['welch_p_value']:.2e}), "
            f"but failed to lift unique buyer penetration ({exp['treatment_any_night_pct']:.2f}% vs {exp['control_any_night_pct']:.2f}%, p = {exp['conversion_p_value']:.4f}) and cut variable CM/user from <strong>₹38.44 to ₹25.71</strong>.",
            tone="neg",
        )
    elif idx == 5:
        note_panel(
            "Key Risks & 3-Point CFO Action Plan",
            "<strong>Risks:</strong> Scaling fixed ₹2,300/store-night burn in low-density hubs; 2.72% night refund rate (1.5× Day).<br><br>"
            "<strong>Actions:</strong> (1) Restore ₹25 night delivery fee (free only above ₹699); (2) Consolidate Hyderabad & Gurugram from 4 night stores to 1–2 hubs (-₹5.15L fixed cost); (3) Enforce ₹299 MOV + night pick-pack QA audit.",
            tone="pos",
        )
