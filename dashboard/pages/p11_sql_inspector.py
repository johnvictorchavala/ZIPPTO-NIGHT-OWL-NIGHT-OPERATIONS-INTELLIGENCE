"""Page 11: SQL Query Inspector — Executes actual DuckDB SQL files live."""

from __future__ import annotations

import streamlit as st

from dashboard.components.widgets import section_heading
from src.config import DUCKDB_PATH, SQL_DIR
from src.metrics import GlobalFilter, execute_sql_inspector

RAW_ONLY_SCRIPTS = {"01_data_profiling.sql", "03_duplicate_detection.sql", "04_timezone_normalization.sql"}


SQL_DESCRIPTIONS = {
    "01_data_profiling.sql": "Profiles raw row counts, nulls, status distribution, city spelling variants, and UTC/IST source systems.",
    "02_data_cleaning.sql": "Normalizes timestamps to IST (+330m), standardizes 13 city strings, deduplicates order_ids, removes test orders, and links -R refunds.",
    "03_duplicate_detection.sql": "Audits duplicate order_id counts across statuses/test flags and verifies zero conflicting fields after normalization.",
    "04_timezone_normalization.sql": "Audits raw UTC rows (legacy_pos) vs IST rows (app) and confirms hourly operating windows.",
    "05_night_day_analysis.sql": "Compares Night (00–04 IST) vs Day since launch including full store-night calendar fixed costs.",
    "06_city_profitability.sql": "Computes city-level Net GMV, order counts, and Night vs Day contribution margins.",
    "07_contribution_margin.sql": "Audits the 896 night-enabled store-nights calendar grid (including zero-order store-nights).",
    "08_customer_retention.sql": "Calculates night customer repeat rate (>=2 orders) and frequency bucket distribution.",
    "09_refund_analysis.sql": "Evaluates refund rates by Night vs Day and by City using parent order linkages.",
    "10_experiment_analysis.sql": "Computes Intent-to-Treat experiment orders per assigned user and relative lift across all 42,000 users.",
    "11_final_12_questions.sql": "Authoritative 12 queries answering every required business question on cleaned data.",
}


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("SQL Query Inspector (Live DuckDB Execution)")
    sql_files = sorted(p.name for p in SQL_DIR.glob("*.sql"))
    sel_file = st.selectbox("Select SQL Script", options=sql_files, index=sql_files.index("11_final_12_questions.sql"))
    st.caption(SQL_DESCRIPTIONS.get(sel_file, "Executable DuckDB SQL module."))

    if sel_file == "02_data_cleaning.sql":
        st.info("`02_data_cleaning.sql` contains DDL `CREATE OR REPLACE TABLE` statements executed during the ETL build. Previewing script source below; select `01` or `03`–`11` for read-only result previews.")
        st.code((SQL_DIR / sel_file).read_text(encoding="utf-8"), language="sql")
        return

    if sel_file in RAW_ONLY_SCRIPTS and not DUCKDB_PATH.exists():
        st.info(
            f"`{sel_file}` queries the raw `raw_orders` table stored in the local `zippto.duckdb` database. "
            "On cloud deployments running from optimized Parquet tables, the full script source is shown below. "
            "Run `python -m src.etl` locally to execute raw-table audit scripts live."
        )
        st.code((SQL_DIR / sel_file).read_text(encoding="utf-8"), language="sql")
        return

    with st.spinner(f"Executing {sel_file} in DuckDB..."):
        results = execute_sql_inspector(sel_file)

    for res in results:
        status_label = f"Statement #{res['statement_no']} — {res['status']} ({res['elapsed_ms']:.1f} ms, {res['rows']} rows)"
        with st.expander(status_label, expanded=(res["statement_no"] <= 3)):
            st.code(res["sql"], language="sql")
            if res["error"]:
                st.error(res["error"])
            elif not res["preview"].empty:
                st.dataframe(res["preview"].head(50), width="stretch", hide_index=True)
                st.download_button(
                    f"Export Result #{res['statement_no']} (CSV)",
                    res["preview"].to_csv(index=False).encode("utf-8"),
                    f"{sel_file.replace('.sql','')}_stmt_{res['statement_no']}.csv",
                    "text/csv",
                    key=f"sql_exp_{sel_file}_{res['statement_no']}",
                )
