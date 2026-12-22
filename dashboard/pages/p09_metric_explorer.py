"""Page 9: Metric Explorer — Definitions, Formulas, Source Tables & SQL."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.widgets import section_heading
from src.metrics import GlobalFilter, get_metric_catalog


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Metric Explorer & Governance Catalog")
    catalog = get_metric_catalog()
    cat_df = pd.DataFrame(catalog)

    selected_name = st.selectbox("Inspect Metric Specification", options=cat_df["metric"].tolist())
    row = cat_df[cat_df["metric"] == selected_name].iloc[0]

    st.markdown(f"**Business Definition:** {row['definition']}")
    st.markdown(f"**Formula:** `{row['formula']}`")
    st.markdown(f"**Source Tables:** `{row['source_tables']}`")
    st.markdown(f"**Calculation Methodology:** {row['methodology']}")
    st.code(row["sql"], language="sql")

    section_heading("Full Metric Dictionary")
    st.dataframe(cat_df[["metric", "definition", "formula", "source_tables", "methodology"]], width="stretch", hide_index=True)
    st.download_button("Export Metric Catalog (CSV)", cat_df.to_csv(index=False).encode("utf-8"), "zippto_metric_catalog.csv", "text/csv")
