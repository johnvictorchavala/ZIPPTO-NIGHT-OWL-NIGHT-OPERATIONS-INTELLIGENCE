"""Data cleaning and transformation orchestration via DuckDB SQL."""

from __future__ import annotations

import logging
import duckdb

from src.config import (
    DELIVERED_PARQUET,
    EXPERIMENT_PARQUET,
    PROCESSED_DIR,
    STORE_NIGHTS_PARQUET,
    STORES_PARQUET,
)
from src.data_loader import run_sql_file

logger = logging.getLogger(__name__)


def execute_cleaning_and_export(con: duckdb.DuckDBPyConnection) -> dict:
    """Run cleaning SQL, construct store-night & experiment tables, and export Parquet files."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    prof_results = run_sql_file(con, "01_data_profiling.sql")
    run_sql_file(con, "02_data_cleaning.sql")

    con.execute("""
        CREATE OR REPLACE TABLE store_nights_grid AS
        WITH calendar_nights AS (
            SELECT CAST(range AS DATE) AS night_date
            FROM range(
                DATE '2026-09-28',
                (SELECT MAX(order_date) FROM orders_delivered_clean WHERE since_launch) + INTERVAL '1 day',
                INTERVAL '1 day'
            )
        ),
        orders_agg AS (
            SELECT
                store_id,
                order_date AS night_date,
                COUNT(*) AS night_orders
            FROM orders_delivered_clean
            WHERE since_launch AND is_night
            GROUP BY store_id, order_date
        )
        SELECT
            s.store_id,
            s.city,
            c.night_date,
            COALESCE(o.night_orders, 0) AS night_orders,
            cs.night_store_cost_per_store_per_night_inr AS store_night_cost
        FROM raw_stores s
        CROSS JOIN calendar_nights c
        CROSS JOIN cost_sheet cs
        LEFT JOIN orders_agg o
            ON s.store_id = o.store_id AND c.night_date = o.night_date
        WHERE s.night_enabled = TRUE
        ORDER BY c.night_date, s.city, s.store_id;
    """)

    con.execute("""
        CREATE OR REPLACE TABLE experiment_users AS
        SELECT
            e.customer_id,
            c.city,
            e.experiment_group,
            e.assigned_at,
            COUNT(o.order_id) AS night_orders,
            COALESCE(SUM(o.gmv), 0.0) AS night_gmv,
            COALESCE(SUM(o.refund_amount), 0.0) AS night_refund_amount,
            COALESCE(SUM(o.net_gmv), 0.0) AS night_net_gmv,
            COALESCE(SUM(o.discount), 0.0) AS night_discount,
            COALESCE(SUM(o.delivery_fee), 0.0) AS night_delivery_fee,
            COALESCE(SUM(o.net_revenue), 0.0) AS night_net_revenue,
            COALESCE(SUM(o.rider_cost + o.packaging_cost), 0.0) AS night_variable_cost
        FROM raw_experiment_assignment e
        INNER JOIN raw_customers c ON e.customer_id = c.customer_id
        LEFT JOIN orders_delivered_clean o
            ON e.customer_id = o.customer_id
            AND o.since_launch = TRUE
            AND o.is_night = TRUE
        GROUP BY e.customer_id, c.city, e.experiment_group, e.assigned_at;
    """)

    con.execute(f"COPY orders_delivered_clean TO '{DELIVERED_PARQUET.as_posix()}' (FORMAT PARQUET);")
    con.execute(f"COPY store_nights_grid TO '{STORE_NIGHTS_PARQUET.as_posix()}' (FORMAT PARQUET);")
    con.execute(f"COPY experiment_users TO '{EXPERIMENT_PARQUET.as_posix()}' (FORMAT PARQUET);")
    con.execute(f"COPY raw_stores TO '{STORES_PARQUET.as_posix()}' (FORMAT PARQUET);")

    logger.info("Cleaned tables exported to Parquet in %s", PROCESSED_DIR)
    return {
        "raw_table_counts": prof_results[0].to_dict(orient="records"),
        "raw_nulls": {k: int(v) for k, v in prof_results[1].to_dict(orient="records")[0].items()},
        "raw_statuses": prof_results[2].to_dict(orient="records"),
        "raw_city_variants": prof_results[3].to_dict(orient="records"),
        "raw_source_audit": prof_results[4].to_dict(orient="records"),
    }
