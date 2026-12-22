"""Page 15: Automated Business Insight Generator."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.widgets import note_panel, section_heading
from src.insight_generator import generate_structured_insights
from src.metrics import GlobalFilter


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Automated Business Insight Generator")
    st.caption("Every insight below is dynamically computed from the active dataset slice and structured as Finding → Numerical Evidence → Business Implication → Recommended Action.")

    insights = generate_structured_insights(gf, bundle)
    if not insights:
        st.info("No insights could be derived for the empty filter slice.")
        return

    for item in insights:
        note_panel(
            item["category"],
            f"<strong>Finding:</strong> {item['finding']}<br>"
            f"<strong>Numerical Evidence:</strong> {item['evidence']}<br>"
            f"<strong>Business Implication:</strong> {item['implication']}<br>"
            f"<strong>Recommended Action:</strong> {item['action']}",
            tone="accent",
        )

    ins_df = pd.DataFrame(insights)
    st.download_button("Export Insights Summary (CSV)", ins_df.to_csv(index=False).encode("utf-8"), "zippto_generated_insights.csv", "text/csv")
