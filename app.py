"""Zippto Night Owl — Enterprise Business Intelligence Platform (Streamlit Entrypoint)."""

from __future__ import annotations

import streamlit as st

from dashboard.components.explanations import render_learning_mode_panel
from dashboard.components.widgets import (
    fmt_inr,
    render_app_header,
    render_breadcrumb_and_filters,
    render_global_filters_sidebar,
)
from dashboard.pages import (
    p01_executive,
    p02_night_vs_day,
    p03_city_performance,
    p04_profitability,
    p05_retention,
    p06_experiment,
    p07_data_quality,
    p08_store_performance,
    p09_metric_explorer,
    p10_data_explorer,
    p11_sql_inspector,
    p12_simulator,
    p13_ai_analyst,
    p14_cfo_decision,
    p15_insight_generator,
    p16_presentation,
    p17_reproducibility,
    p18_questions_12,
    p19_forecast,
    p20_assessment_readiness,
    p99_interview_prep,
)
from dashboard.styles.theme import inject_theme_css
from src.etl import build_pipeline

st.set_page_config(
    page_title="Zippto Night Owl | Night Operations Intelligence",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner="Loading verified Zippto Night Owl analytics engine...")
def load_verified_bundle() -> dict:
    return build_pipeline(force=False)


# Two-tier Left Rail Sections -> Horizontal Pill Views (no dark-mode dropdown dependency!)
SECTIONS = {
    "Overview & P&L": {
        "1. Executive Command Centre": ("Ten core executive KPIs, weekly trends, 4-city comparison, and automated alerts.", p01_executive.render),
        "2. Night vs Day Analysis": ("Full operational and cost comparison between 00:00–04:00 IST and daytime orders.", p02_night_vs_day.render),
        "3. City Performance": ("Net GMV ranking, unit profitability, SLA, and refund rates across all four cities.", p03_city_performance.render),
        "4. Profitability & Cost Analysis": ("Unit economics waterfall, zero-order store-night grid, and refund sensitivity.", p04_profitability.render),
        "5. Store & Night Operations Heatmap": ("Interactive 4-city × night-hour heatmap and 16-store utilization breakdown.", p08_store_performance.render),
    },
    "Growth & Forecast": {
        "6. Customer Behaviour Intelligence": ("Repeat rates, weekly cohorts, daytime cross-shopping comparison, and regression drivers.", p05_retention.render),
        "7. Experiment Deep Dive": ("Randomized free-delivery ITT analysis, 95% CIs, weekly novelty effects, and balance.", p06_experiment.render),
        "8. Four-Week Night Demand Forecast": ("28-day statistical demand estimates with walk-forward holdout metrics and uncertainty bands.", p19_forecast.render),
    },
    "Decision & AI": {
        "9. Business Scenario Simulator": ("Hypothetical CFO lever testing across fees, hours, rider/store costs, MOV, and cities.", p12_simulator.render),
        "10. CFO Decision Centre": ("Dynamic weighted scoring engine evaluating Continue, Modify, or Stop per city.", p14_cfo_decision.render),
        "11. Business Insight Generator": ("Automated diagnostic insights structured as Finding -> Evidence -> Implication -> Action.", p15_insight_generator.render),
        "12. Ask the Data (AI Analyst)": ("Grounded analytical assistant with supporting metrics, SQL snippets, and scope guards.", p13_ai_analyst.render),
    },
    "SQL & Governance": {
        "13. 12 Business Questions & SQL": ("Authoritative answers to all 12 official business questions with locked denominators.", p18_questions_12.render),
        "14. Data Quality & Cleaning": ("Cleaning funnel, UTC->IST audit, refund linkage verification, and validation scorecard.", p07_data_quality.render),
        "15. SQL Query Inspector": ("Live DuckDB execution and CSV export across all 11 project SQL scripts.", p11_sql_inspector.render),
        "16. Metric Explorer": ("Metric catalog with business definitions, formulas, source tables, and SQL.", p09_metric_explorer.render),
        "17. Interactive Data Explorer": ("PII-masked order table with search, sorting, pagination, and CSV export.", p10_data_explorer.render),
    },
    "Reporting & Checks": {
        "18. Executive Presentation Mode": ("Slide-by-slide CFO board deck with ReportLab PDF export.", p16_presentation.render),
        "19. Reproducibility Centre": ("Dataset/cleaning versions, pipeline re-run controls, and validation lineage.", p17_reproducibility.render),
        "20. Assessment Readiness Checker": ("Live programmatic verification of brief requirements and submission readiness.", p20_assessment_readiness.render),
    },
}

PUBLIC_PAGES = {
    page_name: (sec_name, subtitle, fn)
    for sec_name, pages in SECTIONS.items()
    for page_name, (subtitle, fn) in pages.items()
}


def _on_section_change() -> None:
    sec = st.session_state.get("nav_section", next(iter(SECTIONS)))
    pages = list(SECTIONS[sec].keys())
    if st.session_state.get("nav_page_pill") not in pages:
        st.session_state["nav_page_pill"] = pages[0]


def main() -> None:
    if "theme_mode" not in st.session_state:
        st.session_state.theme_mode = "light"
    if "learning_mode" not in st.session_state:
        st.session_state.learning_mode = False
    section_names = list(SECTIONS.keys())
    if st.session_state.get("nav_section") not in SECTIONS:
        st.session_state["nav_section"] = section_names[0]

    with st.sidebar:
        st.markdown(
            """
            <div class="sidebar-brand-card">
                <div class="sidebar-brand-title">ZIPPTO NIGHT OWL</div>
                <div class="sidebar-brand-sub">Night Operations Intelligence &bull; v1.1</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        dark_on = st.toggle("Dark Mode", value=(st.session_state.theme_mode == "dark"), key="theme_toggle")
        st.session_state.theme_mode = "dark" if dark_on else "light"
        learn_on = st.toggle(
            "BI Learning Mode",
            value=st.session_state.learning_mode,
            key="learning_toggle",
            help="Show plain-English business intelligence explanations across the dashboard.",
        )
        st.session_state.learning_mode = learn_on
        st.markdown("---")
        st.markdown("**Workspace Sections**")
        active_sec = st.radio(
            "Section",
            options=section_names,
            label_visibility="collapsed",
            key="nav_section",
            on_change=_on_section_change,
        )
        st.markdown("---")

    t = inject_theme_css(st.session_state.theme_mode)

    try:
        bundle = load_verified_bundle()
    except Exception as exc:
        st.error("Dataset initialization failed. Ensure raw files exist in `data/raw/extracted/` or processed Parquet files in `data/processed/`.")
        st.exception(exc)
        return

    gf = render_global_filters_sidebar()

    with st.sidebar:
        st.markdown("---")
        night = [r for r in bundle["night_vs_day"] if r["is_night"]][0]
        day = [r for r in bundle["night_vs_day"] if not r["is_night"]][0]
        st.caption("Official Baseline (Since Launch)")
        st.metric("Night CM / Order", fmt_inr(night["contribution_margin_per_order"], 2))
        st.metric("Day CM / Order", f"+{fmt_inr(day['contribution_margin_per_order'], 2)}")

    render_app_header(bundle)

    # Private development page routing via ?dev=interview (not shown in public navigation)
    dev_param = st.query_params.get("dev", "")
    if dev_param == "interview":
        render_breadcrumb_and_filters("Private Development", "Interview Preparation", "Internal engineering and business walkthrough notes.", gf)
        p99_interview_prep.render(bundle, gf, t)
        return

    # Horizontal Pill View Bar inside the active section (100% readable in Light & Dark Mode)
    sec_pages = list(SECTIONS[active_sec].keys())
    if st.session_state.get("nav_page_pill") not in sec_pages:
        st.session_state["nav_page_pill"] = sec_pages[0]
    selected_page = st.radio(
        f"{active_sec} Views",
        options=sec_pages,
        horizontal=True,
        label_visibility="collapsed",
        key="nav_page_pill",
    )
    sec_name, subtitle, render_fn = PUBLIC_PAGES[selected_page]
    render_breadcrumb_and_filters(sec_name, selected_page, subtitle, gf)
    if st.session_state.learning_mode:
        render_learning_mode_panel()
    with st.spinner("Updating dashboard metrics for selected filters..."):
        render_fn(bundle, gf, t)


if __name__ == "__main__":
    main()
