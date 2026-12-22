"""Orchestrates the full DuckDB ETL pipeline, validation scorecard, and metadata persistence."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import duckdb

from src.config import (
    ANALYTICS_JSON,
    CLEANING_VERSION,
    DATASET_VERSION,
    DELIVERED_PARQUET,
    DUCKDB_PATH,
    METADATA_DIR,
    PROCESSED_DIR,
    RUN_METADATA_JSON,
    SQL_DIR,
    STORE_NIGHTS_PARQUET,
    load_cost_sheet,
)
from src.data_cleaning import execute_cleaning_and_export
from src.data_loader import load_analytics_bundle, register_raw_tables, run_sql_file
from src.experiment import compute_experiment_stats
from src.validation import run_validation_scorecard

logger = logging.getLogger(__name__)


def build_pipeline(force: bool = True) -> dict:
    """Execute the full DuckDB ETL pipeline, validate results, and save processed artifacts."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)

    if not force and DELIVERED_PARQUET.exists() and ANALYTICS_JSON.exists() and STORE_NIGHTS_PARQUET.exists():
        return load_analytics_bundle()

    if DUCKDB_PATH.exists():
        DUCKDB_PATH.unlink()

    con = duckdb.connect(str(DUCKDB_PATH))
    try:
        register_raw_tables(con)
        profiling = execute_cleaning_and_export(con)

        dup_results = run_sql_file(con, "03_duplicate_detection.sql")
        tz_results = run_sql_file(con, "04_timezone_normalization.sql")
        nd_results = run_sql_file(con, "05_night_day_analysis.sql")
        city_results = run_sql_file(con, "06_city_profitability.sql")
        cm_results = run_sql_file(con, "07_contribution_margin.sql")
        ret_results = run_sql_file(con, "08_customer_retention.sql")
        ref_results = run_sql_file(con, "09_refund_analysis.sql")
        exp_results = run_sql_file(con, "10_experiment_analysis.sql")
        q12_results = run_sql_file(con, "11_final_12_questions.sql")

        exp_users_df = con.execute("SELECT * FROM experiment_users").fetchdf()
        exp_stats = compute_experiment_stats(exp_users_df)
        exp_stats["var_cm_per_user_treatment"] = float(
            [r for r in exp_results[0].to_dict(orient="records") if r["experiment_group"] == "free_delivery"][0]["var_cm_per_assigned_user"]
        )
        exp_stats["var_cm_per_user_control"] = float(
            [r for r in exp_results[0].to_dict(orient="records") if r["experiment_group"] == "control"][0]["var_cm_per_assigned_user"]
        )

        funnel_df = con.execute("""
            SELECT
                (SELECT COUNT(*) FROM raw_orders) AS raw_rows,
                (SELECT COUNT(*) FROM orders_deduped) AS after_dedup,
                (SELECT COUNT(*) FROM orders_deduped WHERE is_test = TRUE) AS test_orders_removed,
                (SELECT COUNT(*) FROM orders_clean_all) AS non_test_unique,
                (SELECT COUNT(*) FROM orders_clean_all WHERE status = 'CANCELLED') AS cancelled_removed,
                (SELECT COUNT(*) FROM orders_clean_all WHERE status = 'REFUNDED') AS refund_rows_linked,
                (SELECT COUNT(*) FROM orders_delivered_clean) AS delivered_clean_all_16w,
                (SELECT COUNT(*) FROM orders_delivered_clean WHERE since_launch) AS delivered_since_launch,
                (SELECT COUNT(*) FROM orders_delivered_clean WHERE since_launch AND is_night) AS night_delivered_since_launch,
                (SELECT COUNT(*) FROM orders_delivered_clean WHERE since_launch AND NOT is_night) AS day_delivered_since_launch,
                (SELECT MIN(created_at_ist) FROM orders_delivered_clean) AS min_ist_all,
                (SELECT MAX(created_at_ist) FROM orders_delivered_clean) AS max_ist_all
        """).fetchdf()

        ref_sens_df = con.execute("""
            WITH sn AS (SELECT SUM(store_night_cost) AS nsc FROM store_nights_grid)
            SELECT
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
                COUNT(*) AS orders,
                ROUND((SUM(0.22 * (gmv - discount) + delivery_fee - refund_amount - rider_cost - packaging_cost)
                       - CASE WHEN is_night THEN MAX(sn.nsc) ELSE 0.0 END) / COUNT(*), 2) AS cm_per_order_full_writeoff
            FROM orders_delivered_clean, sn
            WHERE since_launch
            GROUP BY is_night
        """).fetchdf()

        scorecard = run_validation_scorecard(con)

        q1_ans = int(q12_results[0].iloc[0]["answer"])
        q2_df = q12_results[1]
        q3_row = q12_results[2].iloc[0]
        q4_df = q12_results[3]
        q5_df = q12_results[4]
        q6_df = q12_results[5]
        q7_df = q12_results[6]
        q8_row = q12_results[7].iloc[0]
        q9_df = q12_results[8]
        q10_row = q12_results[9].iloc[0]
        q11_row = q12_results[10].iloc[0]
        q12_df = q12_results[11]

        bundle = {
            "cost_sheet": load_cost_sheet(),
            "funnel": json.loads(funnel_df.to_json(orient="records", date_format="iso"))[0],
            "data_quality": {
                **profiling,
                "duplicate_breakdown": dup_results[1].to_dict(orient="records"),
                "duplicate_conflicts": int(dup_results[2].iloc[0]["duplicate_order_ids_with_conflicting_fields"]),
                "tz_audit": tz_results[0].to_dict(orient="records"),
                "tz_windows": json.loads(tz_results[1].to_json(orient="records", date_format="iso")),
                "validation_scorecard": scorecard,
            },
            "night_vs_day": nd_results[0].to_dict(orient="records"),
            "city_profitability": city_results[0].to_dict(orient="records"),
            "store_night_audit": cm_results[0].to_dict(orient="records")[0],
            "retention": {
                "summary": ret_results[0].to_dict(orient="records")[0],
                "buckets": ret_results[1].to_dict(orient="records"),
            },
            "refund_analysis": {
                "overall": ref_results[0].to_dict(orient="records"),
                "by_city": ref_results[1].to_dict(orient="records"),
                "sensitivity_full_writeoff": ref_sens_df.to_dict(orient="records"),
            },
            "experiment": {
                "sql_summary": exp_results[0].to_dict(orient="records"),
                "stats": exp_stats,
            },
            "questions_12": {
                "q1_delivered_orders": q1_ans,
                "q2_net_gmv_by_city": q2_df.to_dict(orient="records"),
                "q3_night_share_pct": float(q3_row["night_order_share_pct"]),
                "q4_aov": q4_df.to_dict(orient="records"),
                "q5_ontime_pct": q5_df.to_dict(orient="records"),
                "q6_cm_per_order": q6_df.to_dict(orient="records"),
                "q7_city_night_cm": q7_df.to_dict(orient="records"),
                "q8_night_repeat_rate_pct": float(q8_row["night_repeat_rate_pct"]),
                "q8_detail": {k: float(v) for k, v in q8_row.to_dict().items()},
                "q9_refund_rate": q9_df.to_dict(orient="records"),
                "q10_duplicates_removed": int(q10_row["duplicate_order_rows_removed"]),
                "q11_utc_raw_rows": int(q11_row["raw_utc_rows"]),
                "q12_experiment": q12_df.to_dict(orient="records"),
            },
        }

        with open(ANALYTICS_JSON, "w", encoding="utf-8") as f:
            json.dump(bundle, f, indent=2, default=str)

        sql_files = sorted(p.name for p in SQL_DIR.glob("*.sql"))
        run_meta = {
            "dataset_version": DATASET_VERSION,
            "cleaning_version": CLEANING_VERSION,
            "analysis_period_ist": "2026-08-03 06:00:31 to 2026-11-22 23:59:33 IST (16 weeks)",
            "night_launch_ist": "2026-09-28 00:00:00 IST (Weeks 9–16)",
            "last_run_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "sql_scripts": sql_files,
            "validation_passed": all(c["passed"] for c in scorecard),
            "validation_checks_count": len(scorecard),
        }
        with open(RUN_METADATA_JSON, "w", encoding="utf-8") as f:
            json.dump(run_meta, f, indent=2)

        return bundle
    finally:
        con.close()


if __name__ == "__main__":
    build_pipeline(force=True)
    print("ETL pipeline completed and validated.")
