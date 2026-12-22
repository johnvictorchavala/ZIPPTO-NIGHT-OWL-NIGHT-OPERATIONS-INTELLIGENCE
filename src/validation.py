"""Automated data quality scorecard and integrity validation checks."""

from __future__ import annotations

import duckdb
from src.data_loader import get_parquet_connection


def run_validation_scorecard(con: duckdb.DuckDBPyConnection | None = None) -> list[dict]:
    """Execute automated validation checks against cleaned Parquet/DuckDB tables."""
    own_con = False
    if con is None:
        con = get_parquet_connection()
        own_con = True

    try:
        orders_tbl = "orders_delivered_clean" if not own_con else "orders"
        sn_tbl = "store_nights_grid" if not own_con else "store_nights"
        exp_tbl = "experiment_users"

        checks: list[dict] = []

        # 1. Zero duplicate order_ids
        dups = int(con.execute(f"SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM {orders_tbl}").fetchone()[0])
        checks.append({
            "check_id": "DQ-01",
            "check_name": "Zero Duplicate Order IDs",
            "expected": "0 duplicates",
            "observed": f"{dups} duplicates",
            "passed": dups == 0,
        })

        # 2. Zero test orders remaining
        test_cnt = int(con.execute(f"SELECT COUNT(*) FROM {orders_tbl} WHERE customer_id = 'C_TEST_QA'").fetchone()[0])
        checks.append({
            "check_id": "DQ-02",
            "check_name": "Zero QA Test Orders in Delivered Table",
            "expected": "0 test rows",
            "observed": f"{test_cnt} test rows",
            "passed": test_cnt == 0,
        })

        # 3. Zero null delivery durations on DELIVERED orders
        null_dm = int(con.execute(f"SELECT SUM(CASE WHEN delivered_minutes IS NULL THEN 1 ELSE 0 END) FROM {orders_tbl}").fetchone()[0])
        checks.append({
            "check_id": "DQ-03",
            "check_name": "Complete Delivery Time Coverage",
            "expected": "0 nulls",
            "observed": f"{null_dm} nulls",
            "passed": null_dm == 0,
        })

        # 4. Canonical city standardization (4 cities only)
        cities = con.execute(f"SELECT DISTINCT city FROM {orders_tbl} ORDER BY city").fetchdf()["city"].tolist()
        expected_cities = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]
        checks.append({
            "check_id": "DQ-04",
            "check_name": "Canonical City Standardization",
            "expected": ", ".join(expected_cities),
            "observed": ", ".join(cities),
            "passed": cities == expected_cities,
        })

        # 5. Night/Day hour boundary integrity (00:00-03:59 IST only, 0 orders in 04-05)
        night_hrs = sorted(con.execute(f"SELECT DISTINCT order_hour FROM {orders_tbl} WHERE is_night").fetchdf()["order_hour"].tolist())
        gap_cnt = int(con.execute(f"SELECT COUNT(*) FROM {orders_tbl} WHERE order_hour IN (4, 5)").fetchone()[0])
        checks.append({
            "check_id": "DQ-05",
            "check_name": "Night Boundary Integrity (00:00–04:00 IST)",
            "expected": "Hours [0,1,2,3]; 0 orders at 04–05",
            "observed": f"Hours {night_hrs}; {gap_cnt} orders at 04–05",
            "passed": night_hrs == [0, 1, 2, 3] and gap_cnt == 0,
        })

        # 6. Pre-launch night order absence
        pre_night = int(con.execute(f"SELECT COUNT(*) FROM {orders_tbl} WHERE NOT since_launch AND is_night").fetchone()[0])
        checks.append({
            "check_id": "DQ-06",
            "check_name": "Launch Date Boundary (28 Sep 2026 IST)",
            "expected": "0 night orders before launch",
            "observed": f"{pre_night} pre-launch night orders",
            "passed": pre_night == 0,
        })

        # 7. Store-night calendar completeness (16 stores * 56 nights = 896)
        sn_cnt = int(con.execute(f"SELECT COUNT(*) FROM {sn_tbl}").fetchone()[0])
        sn_cost = float(con.execute(f"SELECT SUM(store_night_cost) FROM {sn_tbl}").fetchone()[0])
        checks.append({
            "check_id": "FIN-01",
            "check_name": "Full Store-Night Grid (Incl. Zero-Order Nights)",
            "expected": "896 store-nights (Rs 2,060,800)",
            "observed": f"{sn_cnt} store-nights (Rs {sn_cost:,.0f})",
            "passed": sn_cnt == 896 and abs(sn_cost - 2060800.0) < 1e-2,
        })

        # 8. Experiment ITT denominator completeness (42,000 assigned users)
        exp_users = int(con.execute(f"SELECT COUNT(*) FROM {exp_tbl}").fetchone()[0])
        exp_orders = int(con.execute(f"SELECT SUM(night_orders) FROM {exp_tbl}").fetchone()[0])
        act_night = int(con.execute(f"SELECT COUNT(*) FROM {orders_tbl} WHERE since_launch AND is_night").fetchone()[0])
        checks.append({
            "check_id": "EXP-01",
            "check_name": "Experiment ITT Denominator & Order Reconciliation",
            "expected": f"42,000 assigned users; {act_night:,} night orders",
            "observed": f"{exp_users:,} assigned users; {exp_orders:,} night orders",
            "passed": exp_users == 42000 and exp_orders == act_night,
        })

        # 9. Refund linkage consistency (no positive refund_amount > gmv)
        bad_ref = int(con.execute(f"SELECT COUNT(*) FROM {orders_tbl} WHERE refund_amount > gmv + 1e-6").fetchone()[0])
        checks.append({
            "check_id": "FIN-02",
            "check_name": "Refund Amount Bounded by Parent Order GMV",
            "expected": "0 violations",
            "observed": f"{bad_ref} violations",
            "passed": bad_ref == 0,
        })

        return checks
    finally:
        if own_con:
            con.close()
