"""Page 20: Assessment Readiness & Compliance Checker."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.widgets import note_panel, section_heading
from src.compliance import run_assessment_readiness_checks
from src.metrics import GlobalFilter


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Assessment Readiness & Compliance Checker")
    st.caption(
        "Verifies mandatory brief requirements dynamically against executed DuckDB validations, SQL scripts, "
        "and repository artifacts. Does not invent a score or claim an assessment pass."
    )

    with st.spinner("Running live compliance and artifact verification checks..."):
        res = run_assessment_readiness_checks(bundle)

    rubric_df = pd.DataFrame(res["rubric"])
    rubric_df.columns = [
        "Requirement Category",
        "Brief Weight (pts)",
        "Verification Status",
        "Evidence / Output Location",
        "Validation Result",
        "Outstanding Issues",
    ]
    st.dataframe(rubric_df, width="stretch", hide_index=True)

    section_heading("Submission Readiness Checklist")
    sub_df = pd.DataFrame(res["submission"])
    sub_df.columns = ["Submission Item", "Status", "Current State / Evidence", "Next Step"]
    st.dataframe(sub_df, width="stretch", hide_index=True)

    section_heading("Three-Line Project Description (Copy-Ready)")
    st.code(
        "Zippto Night Owl evaluates 340,249 grocery delivery rows (316,981 cleaned delivered orders) across 16 weeks using DuckDB SQL and Python to determine whether 00:00–04:00 IST delivery makes or loses money.\n"
        "Night orders currently lose -₹24.36/order (-₹7.15L total, led by Hyderabad at -₹54.67/order) due to ₹58 rider payouts, ₹20.61L fixed store-night costs, and a free-delivery experiment that raised frequency +14.85% while eroding variable margin by 33.1%.\n"
        "With an 85.72% repeat rate and 80.31% on-time SLA, our Dynamic CFO Decision Engine recommends MODIFY: end universal ₹0 night delivery, consolidate Hyderabad/Gurugram dark stores, and enforce a ₹299+ MOV.",
        language="text",
    )
    note_panel(
        "Verification Integrity Note",
        "All technical checks (Data Quality, Unit Economics, 12 SQL Questions, Experiment ITT, Interactive Dashboard, One-Page CFO Memo, and AI Scope Guard) are verified programmatically. "
        "External hosting items (GitHub remote push & Streamlit Cloud public URL) remain marked Pending until you push to your public GitHub account.",
        tone="accent",
    )
