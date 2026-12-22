"""Page 17: Reproducibility Centre — Lineage, Metadata, Validation & Pipeline Re-run."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.widgets import metric_card, note_panel, section_heading
from src.config import CLEANING_VERSION, DATASET_VERSION
from src.data_loader import load_run_metadata
from src.etl import build_pipeline
from src.metrics import GlobalFilter
from src.report_generator import generate_pdf_report


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    meta = load_run_metadata()
    scorecard = bundle["data_quality"]["validation_scorecard"]

    section_heading("Reproducibility & Engineering Lineage Centre")

    c = st.columns(4)
    with c[0]:
        metric_card("Dataset Version", meta.get("dataset_version", DATASET_VERSION), "zippto_night_owl_v1.1.zip")
    with c[1]:
        metric_card("Cleaning Version", meta.get("cleaning_version", CLEANING_VERSION), "DuckDB SQL ETL")
    with c[2]:
        metric_card("Last Successful Run", meta.get("last_run_utc", "Verified"), "UTC timestamp")
    with c[3]:
        passed_cnt = sum(1 for s in scorecard if s["passed"])
        metric_card("Validation Scorecard", f"{passed_cnt} / {len(scorecard)} PASS", "Automated integrity suite")

    note_panel(
        "Raw vs Cleaned Data Separation",
        f"<strong>Raw Layer (Immutable):</strong> <code>data/raw/extracted/*.csv</code> and <code>cost_sheet.json</code> are read-only inputs.<br>"
        f"<strong>Processed Layer (Reproducible):</strong> <code>data/processed/orders_delivered.parquet</code>, <code>store_nights.parquet</code>, <code>experiment_users.parquet</code>, and <code>analytics_bundle.json</code>.<br>"
        f"<strong>Analysis Period:</strong> {meta.get('analysis_period_ist', '2026-08-03 to 2026-11-22 IST')} | Night Launch: {meta.get('night_launch_ist', '2026-09-28 00:00:00 IST')}.",
        tone="accent",
    )

    if st.button("Re-run Full DuckDB ETL & Validation Pipeline", type="primary", key="rerun_etl_btn"):
        with st.spinner("Re-executing SQL 01–11, exporting Parquet tables, running validation & regenerating PDF..."):
            new_bundle = build_pipeline(force=True)
            generate_pdf_report(new_bundle)
            st.cache_data.clear()
            st.cache_resource.clear()
        st.success("Full DuckDB ETL pipeline, validation scorecard, and ReportLab PDF regenerated successfully.")
        st.rerun()

    section_heading("SQL Script Inventory & Validation Results")
    st.dataframe(pd.DataFrame(scorecard), width="stretch", hide_index=True)
    if meta.get("sql_scripts"):
        st.write("**Executed SQL Modules:**", ", ".join(f"`{s}`" for s in meta["sql_scripts"]))
