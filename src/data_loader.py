"""Data loading utilities for raw CSV/JSON sources and processed Parquet/DuckDB layers."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import duckdb
import pandas as pd

from src.config import (
    ANALYTICS_JSON,
    DELIVERED_PARQUET,
    EXPERIMENT_PARQUET,
    RAW_EXTRACTED_DIR,
    RUN_METADATA_JSON,
    SQL_DIR,
    STORE_NIGHTS_PARQUET,
    STORES_PARQUET,
)

logger = logging.getLogger(__name__)


def split_sql_statements(sql_text: str) -> list[str]:
    """Split a multi-statement SQL file into executable statements."""
    statements: list[str] = []
    current: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        current.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(current).strip().rstrip(";")
            if stmt:
                statements.append(stmt)
            current = []
    if current:
        stmt = "\n".join(current).strip().rstrip(";")
        if stmt:
            statements.append(stmt)
    return statements


def run_sql_file(con: duckdb.DuckDBPyConnection, filename: str) -> list[pd.DataFrame]:
    """Execute all statements in a SQL file inside DuckDB and return SELECT outputs."""
    sql_path = SQL_DIR / filename
    sql_text = sql_path.read_text(encoding="utf-8")
    results: list[pd.DataFrame] = []
    for stmt in split_sql_statements(sql_text):
        rel = con.execute(stmt)
        if rel.description is not None:
            results.append(rel.fetchdf())
    return results


def register_raw_tables(con: duckdb.DuckDBPyConnection, raw_dir: Path = RAW_EXTRACTED_DIR) -> None:
    """Register raw CSV and JSON sources into DuckDB without altering raw values."""
    required = [
        "orders.csv",
        "customers.csv",
        "stores.csv",
        "riders.csv",
        "experiment_assignment.csv",
        "cost_rider_by_hour.csv",
        "cost_sheet.json",
    ]
    missing = [f for f in required if not (raw_dir / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing raw dataset files in {raw_dir}: {missing}. "
            "Place zippto_night_owl_v1.1.zip extracted files in data/raw/extracted/."
        )

    con.execute(f"CREATE OR REPLACE TABLE raw_orders AS SELECT * FROM read_csv('{(raw_dir / 'orders.csv').as_posix()}', header=true, all_varchar=true);")
    con.execute(f"CREATE OR REPLACE TABLE raw_customers AS SELECT * FROM read_csv_auto('{(raw_dir / 'customers.csv').as_posix()}', header=true);")
    con.execute(f"CREATE OR REPLACE TABLE raw_stores AS SELECT * FROM read_csv_auto('{(raw_dir / 'stores.csv').as_posix()}', header=true);")
    con.execute(f"CREATE OR REPLACE TABLE raw_riders AS SELECT * FROM read_csv_auto('{(raw_dir / 'riders.csv').as_posix()}', header=true);")
    con.execute(f"CREATE OR REPLACE TABLE raw_experiment_assignment AS SELECT * FROM read_csv_auto('{(raw_dir / 'experiment_assignment.csv').as_posix()}', header=true);")
    con.execute(f"CREATE OR REPLACE TABLE cost_rider_by_hour AS SELECT * FROM read_csv_auto('{(raw_dir / 'cost_rider_by_hour.csv').as_posix()}', header=true);")
    con.execute(f"CREATE OR REPLACE TABLE cost_sheet AS SELECT * FROM read_json_auto('{(raw_dir / 'cost_sheet.json').as_posix()}');")


def get_parquet_connection() -> duckdb.DuckDBPyConnection:
    """Create an in-memory DuckDB connection exposing cleaned Parquet tables as views."""
    con = duckdb.connect(database=":memory:")
    con.execute(f"CREATE VIEW orders AS SELECT * FROM read_parquet('{DELIVERED_PARQUET.as_posix()}');")
    con.execute(f"CREATE VIEW store_nights AS SELECT * FROM read_parquet('{STORE_NIGHTS_PARQUET.as_posix()}');")
    con.execute(f"CREATE VIEW experiment_users AS SELECT * FROM read_parquet('{EXPERIMENT_PARQUET.as_posix()}');")
    con.execute(f"CREATE VIEW stores AS SELECT * FROM read_parquet('{STORES_PARQUET.as_posix()}');")
    return con


def query_parquet(sql: str) -> pd.DataFrame:
    """Execute a read-only SQL query against the cleaned Parquet views."""
    con = get_parquet_connection()
    try:
        return con.execute(sql).fetchdf()
    finally:
        con.close()


def load_analytics_bundle() -> dict:
    """Load the precomputed analytics JSON bundle."""
    with open(ANALYTICS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def load_run_metadata() -> dict:
    """Load pipeline execution metadata if present."""
    if RUN_METADATA_JSON.exists():
        with open(RUN_METADATA_JSON, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}
