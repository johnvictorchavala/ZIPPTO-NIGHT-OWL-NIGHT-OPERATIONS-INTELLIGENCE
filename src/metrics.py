"""DuckDB/Parquet analytical query layer supporting global filters, heatmaps,
weekly cohorts, experiment deep-dive, masked data explorer, and SQL inspector.
"""

from __future__ import annotations

from dataclasses import dataclass
import time
import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from src.config import SQL_DIR
from src.data_loader import get_parquet_connection, query_parquet


@dataclass(frozen=True)
class GlobalFilter:
    """Global dashboard filter state."""

    cities: tuple[str, ...] = ("Bengaluru", "Gurugram", "Hyderabad", "Mumbai")
    date_start: str | None = None
    date_end: str | None = None
    weeks: tuple[int, ...] = ()  # 9..16 (since launch); empty = all
    hour_band: str = "All"
    segment: str = "All"  # All | Night | Day (kept compatible)
    experiment_group: str = "All"  # All | free_delivery | control
    stores: tuple[str, ...] = ()
    customer_segment: str = "All"


def _escape_list(items: tuple[str, ...] | list[str]) -> str:
    return ", ".join("'" + str(x).replace("'", "''") + "'" for x in items)


def _hour_band_clause(hour_band: str, p: str = "") -> str | None:
    if hour_band == "Night (00:00–04:00 IST)":
        return f"{p}is_night = TRUE"
    if hour_band == "Day (06:00–23:59 IST)":
        return f"{p}is_night = FALSE"
    if hour_band == "00:00–01:59 (Early Night)":
        return f"{p}order_hour IN (0, 1)"
    if hour_band == "02:00–03:59 (Late Night)":
        return f"{p}order_hour IN (2, 3)"
    if hour_band == "06:00–11:59 (Morning)":
        return f"{p}order_hour BETWEEN 6 AND 11"
    if hour_band == "12:00–17:59 (Afternoon)":
        return f"{p}order_hour BETWEEN 12 AND 17"
    if hour_band == "18:00–23:59 (Evening)":
        return f"{p}order_hour BETWEEN 18 AND 23"
    return None


def build_orders_where(gf: GlobalFilter, since_launch_only: bool = True, alias: str = "") -> str:
    """Build SQL WHERE clause honoring all global filters cleanly."""
    p = f"{alias}." if alias else ""
    clauses: list[str] = []
    if since_launch_only:
        clauses.append(f"{p}since_launch = TRUE")
    if gf.cities:
        clauses.append(f"{p}city IN ({_escape_list(gf.cities)})")
    else:
        clauses.append("1 = 0")
    if gf.date_start:
        clauses.append(f"{p}order_date >= DATE '{gf.date_start}'")
    if gf.date_end:
        clauses.append(f"{p}order_date <= DATE '{gf.date_end}'")
    if gf.weeks:
        wk_expr = f"(1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', {p}order_date) / 7) AS INTEGER))"
        wk_list = ", ".join(str(int(w)) for w in gf.weeks)
        clauses.append(f"{wk_expr} IN ({wk_list})")
    if gf.segment == "Night":
        clauses.append(f"{p}is_night = TRUE")
    elif gf.segment == "Day":
        clauses.append(f"{p}is_night = FALSE")
    hb_clause = _hour_band_clause(gf.hour_band, p)
    if hb_clause:
        clauses.append(hb_clause)
    if gf.experiment_group in ("free_delivery", "control"):
        clauses.append(f"{p}experiment_group = '{gf.experiment_group}'")
    if gf.stores:
        clauses.append(f"{p}store_id IN ({_escape_list(gf.stores)})")
    if gf.customer_segment == "Free Delivery Arm":
        clauses.append(f"{p}experiment_group = 'free_delivery'")
    elif gf.customer_segment == "Control Arm":
        clauses.append(f"{p}experiment_group = 'control'")
    elif gf.customer_segment in ("Repeat (2+ Night Orders)", "One-Time (1 Night Order)"):
        op = ">= 2" if "Repeat" in gf.customer_segment else "= 1"
        clauses.append(
            f"{p}customer_id IN (SELECT customer_id FROM orders WHERE since_launch AND is_night GROUP BY customer_id HAVING COUNT(*) {op})"
        )
    return ("WHERE " + " AND ".join(clauses)) if clauses else ""


def build_store_nights_where(gf: GlobalFilter) -> str:
    """Build matching WHERE clause on store_nights grid (includes zero-order store-nights)."""
    clauses: list[str] = []
    if gf.cities:
        clauses.append(f"city IN ({_escape_list(gf.cities)})")
    else:
        clauses.append("1 = 0")
    if gf.date_start:
        clauses.append(f"night_date >= DATE '{gf.date_start}'")
    if gf.date_end:
        clauses.append(f"night_date <= DATE '{gf.date_end}'")
    if gf.weeks:
        wk_expr = "(1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', night_date) / 7) AS INTEGER))"
        wk_list = ", ".join(str(int(w)) for w in gf.weeks)
        clauses.append(f"{wk_expr} IN ({wk_list})")
    if gf.stores:
        clauses.append(f"store_id IN ({_escape_list(gf.stores)})")
    return ("WHERE " + " AND ".join(clauses)) if clauses else ""


def get_filter_bounds() -> dict:
    """Return min/max dates, city list, and store list for global filter controls."""
    df = query_parquet("""
        SELECT
            MIN(order_date) AS min_date_all,
            MAX(order_date) AS max_date_all,
            MIN(CASE WHEN since_launch THEN order_date END) AS min_date_launch
        FROM orders
    """).iloc[0]
    cities = query_parquet("SELECT DISTINCT city FROM orders ORDER BY city")["city"].tolist()
    stores_df = query_parquet("SELECT store_id, city, night_enabled FROM stores ORDER BY city, store_id")
    return {
        "cities": cities,
        "stores_df": stores_df,
        "min_date_all": pd.to_datetime(df["min_date_all"]).date(),
        "max_date_all": pd.to_datetime(df["max_date_all"]).date(),
        "min_date_launch": pd.to_datetime(df["min_date_launch"]).date(),
    }


def compute_filter_diagnostics(gf: GlobalFilter) -> dict:
    """Compute exact sequential record counts across every global filter stage
    plus leave-one-out recovery counts when the combined result is zero.
    """
    all_cities = ("Bengaluru", "Gurugram", "Hyderabad", "Mumbai")
    steps = [
        ("Total Records (Since Launch Baseline)", GlobalFilter(cities=all_cities)),
        ("After City Filter", GlobalFilter(cities=gf.cities)),
        ("After Date Range Filter", GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end)),
        ("After Week Filter", GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks)),
        ("After Hour Band Filter", GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks, hour_band=gf.hour_band)),
        ("After Experiment Group Filter", GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks, hour_band=gf.hour_band, experiment_group=gf.experiment_group)),
        ("After Store Filter", GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks, hour_band=gf.hour_band, experiment_group=gf.experiment_group, stores=gf.stores)),
        ("Final Matching Records (After Customer Seg)", gf),
    ]
    rows = []
    prev_cnt = None
    first_zero_stage = None
    for label, stage_gf in steps:
        where_sql = build_orders_where(stage_gf, since_launch_only=True)
        cnt = int(query_parquet(f"SELECT COUNT(*) FROM orders {where_sql}").iloc[0, 0])
        removed = 0 if prev_cnt is None else prev_cnt - cnt
        if cnt == 0 and first_zero_stage is None and prev_cnt is not None and prev_cnt > 0:
            first_zero_stage = label
        rows.append({"Filter Stage": label, "Records Remaining": cnt, "Records Removed": removed})
        prev_cnt = cnt

    # Leave-one-out recovery counts if final count is zero (identifies restrictive filters accurately)
    recovery: dict[str, int] = {}
    if prev_cnt == 0:
        leave_out_specs = {
            "city": GlobalFilter(cities=all_cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks, hour_band=gf.hour_band, experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment),
            "dates": GlobalFilter(cities=gf.cities, date_start=None, date_end=None, weeks=gf.weeks, hour_band=gf.hour_band, experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment),
            "weeks": GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=(), hour_band=gf.hour_band, experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment),
            "hour_band": GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks, hour_band="All", experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment),
            "experiment_group": GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks, hour_band=gf.hour_band, experiment_group="All", stores=gf.stores, customer_segment=gf.customer_segment),
            "stores": GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks, hour_band=gf.hour_band, experiment_group=gf.experiment_group, stores=(), customer_segment=gf.customer_segment),
            "customer_segment": GlobalFilter(cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end, weeks=gf.weeks, hour_band=gf.hour_band, experiment_group=gf.experiment_group, stores=gf.stores, customer_segment="All"),
        }
        for fk, lgf in leave_out_specs.items():
            w_sql = build_orders_where(lgf, since_launch_only=True)
            recovery[fk] = int(query_parquet(f"SELECT COUNT(*) FROM orders {w_sql}").iloc[0, 0])

    return {
        "stages": pd.DataFrame(rows),
        "final_count": int(prev_cnt or 0),
        "first_zero_stage": first_zero_stage,
        "leave_one_out_recovery": recovery,
    }


def get_filtered_night_day_metrics(gf: GlobalFilter) -> pd.DataFrame:
    """Compute Night vs Day KPIs for the active global filter slice."""
    where_o = build_orders_where(gf, since_launch_only=True)
    where_sn = build_store_nights_where(gf)
    # Scale fixed store cost proportionally if a sub-band of night hours (e.g. 2 of 4 hours) is selected
    hr_factor = 0.5 if gf.hour_band in ("00:00–01:59 (Early Night)", "02:00–03:59 (Late Night)") else 1.0
    sql = f"""
        WITH sn AS (
            SELECT
                COUNT(*) AS total_store_nights,
                COALESCE(SUM(store_night_cost), 0.0) * {hr_factor} AS total_night_store_cost
            FROM store_nights
            {where_sn}
        ),
        agg AS (
            SELECT
                is_night,
                CASE WHEN is_night THEN 'Night (00:00–04:00 IST)' ELSE 'Day (06:00–23:59 IST)' END AS segment,
                COUNT(*) AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(refund_amount) AS refunded_gmv,
                SUM(net_gmv) AS net_gmv,
                AVG(gmv) AS aov,
                SUM(refund_amount) * 100.0 / NULLIF(SUM(gmv), 0) AS refund_rate_pct,
                AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct,
                SUM(discount) AS discounts,
                SUM(delivery_fee) AS delivery_fees,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost) AS rider_cost,
                SUM(packaging_cost) AS packaging_cost
            FROM orders
            {where_o}
            GROUP BY is_night
        )
        SELECT
            agg.*,
            CASE WHEN agg.is_night THEN sn.total_store_nights ELSE 0 END AS store_nights,
            CASE WHEN agg.is_night THEN sn.total_night_store_cost ELSE 0.0 END AS night_store_cost,
            (agg.net_revenue - agg.rider_cost - agg.packaging_cost
             - CASE WHEN agg.is_night THEN sn.total_night_store_cost ELSE 0.0 END) AS contribution_margin,
            (agg.net_revenue - agg.rider_cost - agg.packaging_cost
             - CASE WHEN agg.is_night THEN sn.total_night_store_cost ELSE 0.0 END) / NULLIF(agg.orders, 0) AS cm_per_order
        FROM agg, sn
        ORDER BY agg.is_night DESC
    """
    return query_parquet(sql)


def get_filtered_city_metrics(gf: GlobalFilter) -> pd.DataFrame:
    """Compute City x Night/Day metrics for the active global filter slice."""
    where_o = build_orders_where(gf, since_launch_only=True)
    where_sn = build_store_nights_where(gf)
    hr_factor = 0.5 if gf.hour_band in ("00:00–01:59 (Early Night)", "02:00–03:59 (Late Night)") else 1.0
    sql = f"""
        WITH sn_city AS (
            SELECT
                city,
                COUNT(*) AS store_nights,
                COALESCE(SUM(store_night_cost), 0.0) * {hr_factor} AS city_night_store_cost
            FROM store_nights
            {where_sn}
            GROUP BY city
        ),
        ord_city AS (
            SELECT
                city,
                is_night,
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
                COUNT(*) AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(refund_amount) AS refunded_gmv,
                SUM(net_gmv) AS net_gmv,
                AVG(gmv) AS aov,
                SUM(refund_amount) * 100.0 / NULLIF(SUM(gmv), 0) AS refund_rate_pct,
                AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost) AS rider_cost,
                SUM(packaging_cost) AS packaging_cost
            FROM orders
            {where_o}
            GROUP BY city, is_night
        )
        SELECT
            o.*,
            CASE WHEN o.is_night THEN COALESCE(s.store_nights, 0) ELSE 0 END AS store_nights,
            CASE WHEN o.is_night THEN COALESCE(s.city_night_store_cost, 0.0) ELSE 0.0 END AS night_store_cost,
            (o.net_revenue - o.rider_cost - o.packaging_cost
             - CASE WHEN o.is_night THEN COALESCE(s.city_night_store_cost, 0.0) ELSE 0.0 END) AS contribution_margin,
            (o.net_revenue - o.rider_cost - o.packaging_cost
             - CASE WHEN o.is_night THEN COALESCE(s.city_night_store_cost, 0.0) ELSE 0.0 END) / NULLIF(o.orders, 0) AS cm_per_order
        FROM ord_city o
        LEFT JOIN sn_city s ON o.city = s.city
        ORDER BY o.is_night DESC, cm_per_order ASC
    """
    return query_parquet(sql)


def get_night_city_hour_matrix(gf: GlobalFilter) -> pd.DataFrame:
    """Compute 4 cities x 4 night hours (00, 01, 02, 03 IST) metrics for interactive heatmap.

    Fixed store-night cost is allocated equally (25% per open hour) across the 4 operating hours.
    """
    night_gf = GlobalFilter(
        cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end,
        weeks=gf.weeks, hour_band=gf.hour_band, segment="Night",
        experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment,
    )
    where_o = build_orders_where(night_gf, since_launch_only=True)
    where_sn = build_store_nights_where(night_gf)
    return query_parquet(f"""
        WITH sn_city AS (
            SELECT city, COALESCE(SUM(store_night_cost), 0.0) / 4.0 AS store_cost_per_hour
            FROM store_nights
            {where_sn}
            GROUP BY city
        ),
        ord AS (
            SELECT
                city,
                order_hour,
                COUNT(*) AS orders,
                ROUND(SUM(net_gmv), 2) AS net_gmv,
                ROUND(SUM(net_revenue), 2) AS net_revenue,
                ROUND(SUM(rider_cost), 2) AS rider_cost,
                ROUND(SUM(packaging_cost), 2) AS packaging_cost,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS on_time_pct
            FROM orders
            {where_o}
            GROUP BY city, order_hour
        )
        SELECT
            o.*,
            ROUND(COALESCE(s.store_cost_per_hour, 0.0), 2) AS alloc_store_cost,
            ROUND(o.net_revenue - o.rider_cost - o.packaging_cost, 2) AS variable_cm,
            ROUND(o.net_revenue - o.rider_cost - o.packaging_cost - COALESCE(s.store_cost_per_hour, 0.0), 2) AS contribution_margin,
            ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - COALESCE(s.store_cost_per_hour, 0.0)) / NULLIF(o.orders, 0), 2) AS cm_per_order
        FROM ord o
        LEFT JOIN sn_city s ON o.city = s.city
        ORDER BY o.city, o.order_hour
    """)


def get_filtered_city_retention(gf: GlobalFilter) -> pd.DataFrame:
    """Compute city-wise night customer repeat rates under active global filters."""
    where_o = build_orders_where(GlobalFilter(
        cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end,
        weeks=gf.weeks, hour_band=gf.hour_band, segment="Night",
        experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment,
    ), since_launch_only=True)
    return query_parquet(f"""
        WITH cust AS (
            SELECT customer_id, city, COUNT(*) AS night_orders
            FROM orders
            {where_o}
            GROUP BY customer_id, city
        )
        SELECT
            city,
            COUNT(*) AS night_customers,
            SUM(CASE WHEN night_orders = 1 THEN 1 ELSE 0 END) AS one_time_customers,
            SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
            ROUND(SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0), 2) AS repeat_rate_pct,
            ROUND(AVG(night_orders), 2) AS avg_orders_per_cust
        FROM cust
        GROUP BY city
        ORDER BY repeat_rate_pct DESC
    """)


def get_weekly_night_cohorts(gf: GlobalFilter) -> pd.DataFrame:
    """Compute weekly cohort retention matrix for Night customers (Weeks 9–16)."""
    where_o = build_orders_where(GlobalFilter(
        cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end,
        weeks=gf.weeks, hour_band=gf.hour_band, segment="Night",
        experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment,
    ), since_launch_only=True)
    return query_parquet(f"""
        WITH cust_weeks AS (
            SELECT
                customer_id,
                1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', order_date) / 7) AS INTEGER) AS order_week
            FROM orders
            {where_o}
            GROUP BY 1, 2
        ),
        cohort_base AS (
            SELECT customer_id, MIN(order_week) AS cohort_week
            FROM cust_weeks
            GROUP BY customer_id
        ),
        cohort_sizes AS (
            SELECT cohort_week, COUNT(*) AS cohort_users
            FROM cohort_base
            GROUP BY cohort_week
        )
        SELECT
            b.cohort_week,
            s.cohort_users,
            cw.order_week - b.cohort_week AS week_offset,
            COUNT(DISTINCT cw.customer_id) AS active_users,
            ROUND(COUNT(DISTINCT cw.customer_id) * 100.0 / s.cohort_users, 1) AS retention_pct
        FROM cohort_base b
        JOIN cohort_sizes s ON b.cohort_week = s.cohort_week
        JOIN cust_weeks cw ON b.customer_id = cw.customer_id
        GROUP BY 1, 2, 3
        ORDER BY 1, 3
    """)


def get_night_user_daytime_comparison(gf: GlobalFilter) -> dict:
    """Compare daytime ordering behavior (06:00–23:59 IST) of Night Users vs Day-Only Users."""
    where_all = build_orders_where(GlobalFilter(
        cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end,
        weeks=gf.weeks, segment="All",
        experiment_group=gf.experiment_group, stores=gf.stores, customer_segment="All",
    ), since_launch_only=True)
    df = query_parquet(f"""
        WITH night_users AS (
            SELECT DISTINCT customer_id
            FROM orders
            {where_all} AND is_night = TRUE
        ),
        day_user_agg AS (
            SELECT
                o.customer_id,
                CASE WHEN nu.customer_id IS NOT NULL THEN 'Night Buyers (Daytime Orders)' ELSE 'Day-Only Buyers' END AS cohort_group,
                COUNT(*) AS day_orders,
                SUM(o.gmv) AS day_gross_gmv,
                SUM(o.net_gmv) AS day_net_gmv,
                SUM(o.refund_amount) AS day_refund_amount,
                SUM(CASE WHEN o.is_on_time THEN 1 ELSE 0 END) AS day_ontime_cnt
            FROM orders o
            LEFT JOIN night_users nu ON o.customer_id = nu.customer_id
            {where_all.replace('WHERE ', 'WHERE o.') if where_all else 'WHERE 1=1'} AND o.is_night = FALSE
            GROUP BY 1, 2
        )
        SELECT * FROM day_user_agg
    """)
    if df.empty:
        return {"summary": pd.DataFrame(), "p_value_orders": 1.0, "p_value_aov": 1.0}

    summary = (
        df.groupby("cohort_group", as_index=False)
        .agg(
            customers=("customer_id", "count"),
            day_orders=("day_orders", "sum"),
            avg_day_orders_per_user=("day_orders", "mean"),
            day_gross_gmv=("day_gross_gmv", "sum"),
            day_net_gmv=("day_net_gmv", "sum"),
            day_refund_amount=("day_refund_amount", "sum"),
            day_ontime_cnt=("day_ontime_cnt", "sum"),
        )
    )
    summary["day_aov"] = summary["day_gross_gmv"] / summary["day_orders"]
    summary["day_refund_rate_pct"] = summary["day_refund_amount"] / summary["day_gross_gmv"] * 100.0
    summary["day_ontime_pct"] = summary["day_ontime_cnt"] / summary["day_orders"] * 100.0

    g1 = df[df["cohort_group"] == "Night Buyers (Daytime Orders)"]
    g2 = df[df["cohort_group"] == "Day-Only Buyers"]
    p_ord = float(stats.ttest_ind(g1["day_orders"], g2["day_orders"], equal_var=False)[1]) if len(g1) > 1 and len(g2) > 1 else 1.0
    p_aov = float(stats.ttest_ind(g1["day_gross_gmv"] / g1["day_orders"], g2["day_gross_gmv"] / g2["day_orders"], equal_var=False)[1]) if len(g1) > 1 and len(g2) > 1 else 1.0
    return {"summary": summary, "p_value_orders": p_ord, "p_value_aov": p_aov}


def get_weekly_experiment_performance() -> pd.DataFrame:
    """Compute weekly (Weeks 9–16) experiment performance to inspect novelty effects over time."""
    return query_parquet("""
        WITH arm_sizes AS (
            SELECT experiment_group, COUNT(*) AS assigned_users
            FROM experiment_users
            GROUP BY experiment_group
        ),
        wk_orders AS (
            SELECT
                1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', o.order_date) / 7) AS INTEGER) AS week_num,
                o.experiment_group,
                COUNT(*) AS night_orders,
                COUNT(DISTINCT o.customer_id) AS ordering_users,
                ROUND(AVG(o.gmv), 2) AS aov,
                ROUND(SUM(o.net_revenue - o.rider_cost - o.packaging_cost), 2) AS var_cm
            FROM orders o
            WHERE o.since_launch = TRUE AND o.is_night = TRUE
            GROUP BY 1, 2
        )
        SELECT
            w.week_num,
            w.experiment_group,
            a.assigned_users,
            w.night_orders,
            w.ordering_users,
            ROUND(w.ordering_users * 100.0 / a.assigned_users, 2) AS conversion_pct,
            ROUND(w.night_orders * 1.0 / a.assigned_users, 4) AS orders_per_assigned_user,
            w.aov,
            ROUND(w.var_cm / w.night_orders, 2) AS var_cm_per_order,
            ROUND(w.var_cm / a.assigned_users, 2) AS var_cm_per_assigned_user
        FROM wk_orders w
        JOIN arm_sizes a ON w.experiment_group = a.experiment_group
        ORDER BY w.week_num, w.experiment_group DESC
    """)


def get_daily_and_weekly_trends(gf: GlobalFilter, since_launch_only: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return daily and weekly order/GMV/CM trends under global filters."""
    where_o = build_orders_where(gf, since_launch_only=since_launch_only)
    where_sn = build_store_nights_where(gf)
    daily = query_parquet(f"""
        WITH sn_daily AS (
            SELECT night_date, SUM(store_night_cost) AS night_store_cost
            FROM store_nights
            {where_sn}
            GROUP BY night_date
        ),
        daily_orders AS (
            SELECT
                order_date,
                is_night,
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
                COUNT(*) AS orders,
                SUM(net_gmv) AS net_gmv,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost + packaging_cost) AS direct_cost
            FROM orders
            {where_o}
            GROUP BY order_date, is_night
        )
        SELECT
            d.order_date,
            d.is_night,
            d.segment,
            d.orders,
            d.net_gmv,
            d.net_revenue - d.direct_cost - CASE WHEN d.is_night THEN COALESCE(sn.night_store_cost, 0.0) ELSE 0.0 END AS contribution_margin
        FROM daily_orders d
        LEFT JOIN sn_daily sn ON d.order_date = sn.night_date
        ORDER BY d.order_date, d.is_night DESC
    """)
    weekly = query_parquet(f"""
        SELECT
            1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', order_date) / 7) AS INTEGER) AS week_num,
            DATE_TRUNC('week', order_date) AS week_start,
            CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
            COUNT(*) AS orders,
            SUM(net_gmv) AS net_gmv
        FROM orders
        {where_o}
        GROUP BY 1, 2, 3
        ORDER BY 1, 3 DESC
    """)
    return daily, weekly


def get_hourly_profile(gf: GlobalFilter) -> pd.DataFrame:
    """Return hourly performance metrics (00–23 IST) since launch under global filters."""
    where_o = build_orders_where(gf, since_launch_only=True)
    return query_parquet(f"""
        SELECT
            order_hour,
            is_night,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS on_time_pct,
            ROUND(SUM(refund_amount) * 100.0 / NULLIF(SUM(gmv), 0), 2) AS refund_rate_pct,
            ROUND(AVG(rider_cost), 2) AS rider_cost_per_order,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(SUM(net_revenue - rider_cost - packaging_cost) / NULLIF(COUNT(*), 0), 2) AS var_cm_per_order
        FROM orders
        {where_o}
        GROUP BY order_hour, is_night
        ORDER BY order_hour
    """)


def get_store_level_performance(gf: GlobalFilter) -> pd.DataFrame:
    """Return store-level night performance across night-enabled stores, including zero-order store-nights."""
    where_sn = build_store_nights_where(gf)
    where_o = build_orders_where(GlobalFilter(
        cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end,
        weeks=gf.weeks, hour_band=gf.hour_band, segment="Night",
        experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment,
    ), since_launch_only=True)
    return query_parquet(f"""
        WITH sn AS (
            SELECT
                store_id,
                city,
                COUNT(*) AS total_store_nights,
                SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
                SUM(store_night_cost) AS store_operating_cost
            FROM store_nights
            {where_sn}
            GROUP BY store_id, city
        ),
        ord AS (
            SELECT
                store_id,
                COUNT(*) AS night_orders,
                ROUND(SUM(gmv), 2) AS gross_gmv,
                ROUND(SUM(net_gmv), 2) AS net_gmv,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS on_time_pct,
                ROUND(SUM(net_revenue), 2) AS net_revenue,
                ROUND(SUM(rider_cost), 2) AS rider_cost,
                ROUND(SUM(packaging_cost), 2) AS packaging_cost
            FROM orders
            {where_o}
            GROUP BY store_id
        )
        SELECT
            sn.store_id,
            sn.city,
            sn.total_store_nights,
            sn.zero_order_store_nights,
            COALESCE(ord.night_orders, 0) AS night_orders,
            ROUND(COALESCE(ord.night_orders, 0) * 1.0 / NULLIF(sn.total_store_nights, 0), 2) AS avg_orders_per_night,
            COALESCE(ord.net_gmv, 0.0) AS net_gmv,
            COALESCE(ord.aov, 0.0) AS aov,
            COALESCE(ord.on_time_pct, 0.0) AS on_time_pct,
            COALESCE(ord.rider_cost, 0.0) AS rider_cost,
            COALESCE(ord.packaging_cost, 0.0) AS packaging_cost,
            sn.store_operating_cost,
            ROUND(COALESCE(ord.net_revenue, 0.0) - COALESCE(ord.rider_cost, 0.0) - COALESCE(ord.packaging_cost, 0.0) - sn.store_operating_cost, 2) AS night_cm,
            ROUND((COALESCE(ord.net_revenue, 0.0) - COALESCE(ord.rider_cost, 0.0) - COALESCE(ord.packaging_cost, 0.0) - sn.store_operating_cost) / NULLIF(ord.night_orders, 0), 2) AS cm_per_order
        FROM sn
        LEFT JOIN ord ON sn.store_id = ord.store_id
        ORDER BY cm_per_order ASC NULLS FIRST
    """)


def get_masked_orders_page(
    gf: GlobalFilter,
    search_term: str = "",
    sort_col: str = "created_at_ist",
    sort_desc: bool = True,
    page: int = 1,
    page_size: int = 50,
    since_launch_only: bool = True,
) -> tuple[pd.DataFrame, int]:
    """Return paginated, PII-masked order records for the Interactive Data Explorer."""
    where_o = build_orders_where(gf, since_launch_only=since_launch_only)
    extra = ""
    if search_term.strip():
        q = search_term.strip().replace("'", "''")
        extra = f" AND (order_id ILIKE '%{q}%' OR store_id ILIKE '%{q}%' OR city ILIKE '%{q}%' OR COALESCE(promo_code,'') ILIKE '%{q}%')"
    full_where = (where_o + extra) if where_o else ("WHERE 1=1" + extra)

    allowed_sort = {"created_at_ist", "gmv", "net_gmv", "discount", "delivery_fee", "delivered_minutes", "city"}
    safe_sort = sort_col if sort_col in allowed_sort else "created_at_ist"
    direction = "DESC" if sort_desc else "ASC"
    offset = max(0, (page - 1) * page_size)

    total = int(query_parquet(f"SELECT COUNT(*) FROM orders {full_where}").iloc[0, 0])
    df = query_parquet(f"""
        SELECT
            order_id,
            CONCAT(LEFT(customer_id, 2), '****', RIGHT(customer_id, 2)) AS masked_customer_id,
            store_id,
            CONCAT(LEFT(rider_id, 4), '***') AS masked_rider_id,
            city,
            created_at_ist,
            CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS window,
            gmv,
            discount,
            delivery_fee,
            refund_amount,
            net_gmv,
            promo_code,
            promised_minutes,
            delivered_minutes,
            is_on_time,
            experiment_group
        FROM orders
        {full_where}
        ORDER BY {safe_sort} {direction}
        LIMIT {int(page_size)} OFFSET {int(offset)}
    """)
    return df, total


def get_retention_details(gf: GlobalFilter) -> dict:
    """Return retention summary, histogram, ecosystem overlap, and city breakdown."""
    where_night = build_orders_where(GlobalFilter(
        cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end,
        weeks=gf.weeks, hour_band=gf.hour_band, segment="Night",
        experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment,
    ), since_launch_only=True)
    where_all = build_orders_where(GlobalFilter(
        cities=gf.cities, date_start=gf.date_start, date_end=gf.date_end,
        weeks=gf.weeks, hour_band=gf.hour_band, segment="All",
        experiment_group=gf.experiment_group, stores=gf.stores, customer_segment=gf.customer_segment,
    ), since_launch_only=True)

    summary = query_parquet(f"""
        WITH cust AS (
            SELECT customer_id, COUNT(*) AS cnt, AVG(gmv) AS avg_gmv
            FROM orders
            {where_night}
            GROUP BY customer_id
        )
        SELECT
            COUNT(*) AS night_customers,
            SUM(CASE WHEN cnt = 1 THEN 1 ELSE 0 END) AS one_time_customers,
            SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
            ROUND(SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0), 2) AS repeat_rate_pct,
            ROUND(AVG(cnt), 2) AS avg_orders_per_customer,
            COALESCE(MAX(cnt), 0) AS max_orders,
            ROUND(AVG(CASE WHEN cnt >= 2 THEN avg_gmv END), 2) AS repeat_aov,
            ROUND(AVG(CASE WHEN cnt = 1 THEN avg_gmv END), 2) AS onetime_aov
        FROM cust
    """).iloc[0].to_dict()

    hist = query_parquet(f"""
        WITH cust AS (
            SELECT customer_id, COUNT(*) AS night_orders
            FROM orders
            {where_night}
            GROUP BY customer_id
        )
        SELECT night_orders, COUNT(*) AS customers
        FROM cust
        GROUP BY night_orders
        ORDER BY night_orders
    """)

    overlap = query_parquet(f"""
        WITH cf AS (
            SELECT
                customer_id,
                MAX(CASE WHEN is_night THEN 1 ELSE 0 END) AS has_night,
                MAX(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS has_day
            FROM orders
            {where_all}
            GROUP BY customer_id
        )
        SELECT
            CASE
                WHEN has_night = 1 AND has_day = 1 THEN 'Both Night & Day'
                WHEN has_night = 1 AND has_day = 0 THEN 'Night-Only'
                ELSE 'Day-Only'
            END AS customer_segment,
            COUNT(*) AS customers
        FROM cf
        GROUP BY 1
        ORDER BY customers DESC
    """)
    return {"summary": summary, "histogram": hist, "overlap": overlap, "by_city": get_filtered_city_retention(gf)}


def fit_night_repeat_driver_model() -> pd.DataFrame:
    """Fit a scikit-learn logistic regression predicting repeat night buying (2+ orders)."""
    df = query_parquet("""
        WITH ranked AS (
            SELECT
                customer_id,
                gmv,
                discount,
                CASE WHEN is_on_time THEN 1 ELSE 0 END AS on_time_flag,
                CASE WHEN refund_amount > 0 THEN 1 ELSE 0 END AS refund_flag,
                CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END AS free_delivery_arm,
                ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY created_at_ist) AS rn,
                COUNT(*) OVER (PARTITION BY customer_id) AS total_night_orders
            FROM orders
            WHERE since_launch = TRUE AND is_night = TRUE
        )
        SELECT
            gmv AS first_gmv,
            CASE WHEN discount > 0 THEN 1 ELSE 0 END AS used_promo,
            free_delivery_arm,
            on_time_flag,
            refund_flag,
            CASE WHEN total_night_orders >= 2 THEN 1 ELSE 0 END AS is_repeat
        FROM ranked
        WHERE rn = 1
    """)
    features = ["first_gmv", "used_promo", "free_delivery_arm", "on_time_flag", "refund_flag"]
    X = df[features].to_numpy(dtype=float)
    y = df["is_repeat"].to_numpy(dtype=int)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    clf = LogisticRegression(max_iter=500, random_state=42)
    clf.fit(X_scaled, y)
    auc = round(float(roc_auc_score(y, clf.predict_proba(X_scaled)[:, 1])), 4)
    labels = {
        "first_gmv": "First Night Basket GMV (1 SD)",
        "used_promo": "Used Night Promo Code",
        "free_delivery_arm": "Free-Delivery Experiment Arm",
        "on_time_flag": "First Order Delivered On-Time",
        "refund_flag": "Experienced Refund on First Order",
    }
    return pd.DataFrame({
        "Feature": [labels[f] for f in features],
        "Std Log-Odds Coef": np.round(clf.coef_[0], 4),
        "Odds Ratio": np.round(np.exp(clf.coef_[0]), 4),
        "Model ROC-AUC": [auc] * len(features),
    }).sort_values("Std Log-Odds Coef", ascending=False)


def execute_sql_inspector(filename: str) -> list[dict]:
    """Execute one of the project SQL scripts against DuckDB and return statement statuses & previews."""
    from src.config import DUCKDB_PATH
    from src.data_loader import split_sql_statements

    sql_text = (SQL_DIR / filename).read_text(encoding="utf-8")
    stmts = split_sql_statements(sql_text)
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True) if DUCKDB_PATH.exists() else get_parquet_connection()
    outputs: list[dict] = []
    try:
        for idx, stmt in enumerate(stmts, start=1):
            t0 = time.perf_counter()
            try:
                rel = con.execute(stmt)
                df = rel.fetchdf() if rel.description is not None else pd.DataFrame()
                ms = (time.perf_counter() - t0) * 1000.0
                outputs.append({
                    "statement_no": idx,
                    "sql": stmt,
                    "status": "SUCCESS",
                    "elapsed_ms": round(ms, 2),
                    "rows": len(df),
                    "preview": df,
                    "error": None,
                })
            except Exception as exc:
                ms = (time.perf_counter() - t0) * 1000.0
                outputs.append({
                    "statement_no": idx,
                    "sql": stmt,
                    "status": "ERROR",
                    "elapsed_ms": round(ms, 2),
                    "rows": 0,
                    "preview": pd.DataFrame(),
                    "error": str(exc),
                })
    finally:
        con.close()
    return outputs


def get_metric_catalog() -> list[dict]:
    """Return authoritative metric definitions, formulas, source tables, and SQL queries."""
    return [
        {
            "metric": "Cleaned Delivered Orders (16 Weeks)",
            "definition": "Total unique, non-test orders with status = DELIVERED across the 16-week dataset.",
            "formula": "COUNT(DISTINCT order_id) WHERE is_test = FALSE AND status = 'DELIVERED'",
            "source_tables": "orders.csv",
            "methodology": "Remove 3,702 duplicate order_id rows, 900 test orders, 8,661 cancelled orders, and separate 10,005 -R refund rows.",
            "sql": "SELECT COUNT(*) AS delivered_orders FROM orders_delivered_clean;",
        },
        {
            "metric": "Net GMV (Since Launch)",
            "definition": "Gross Merchandise Value minus linked refund amounts for delivered orders on/after 28 Sep 2026 00:00 IST.",
            "formula": "SUM(gmv) - SUM(ABS(refund_gmv))",
            "source_tables": "orders.csv (DELIVERED + REFUNDED joined on base order_id)",
            "methodology": "Join -R refund rows to parent DELIVERED order via REPLACE(order_id, '-R', '') so refund timing (+6h) does not misclassify Night/Day.",
            "sql": "SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv FROM orders_delivered_clean WHERE since_launch GROUP BY city ORDER BY net_gmv DESC;",
        },
        {
            "metric": "Night Order Share (%)",
            "definition": "Percentage of delivered orders since launch placed between 00:00 and 03:59:59 IST.",
            "formula": "(Night Delivered Orders / Total Delivered Orders Since Launch) * 100",
            "source_tables": "orders.csv (IST normalized)",
            "methodology": "Convert legacy_pos UTC timestamps (+330 min) to IST prior to extracting hour.",
            "sql": "SELECT ROUND(SUM(CASE WHEN is_night THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 4) AS night_share_pct FROM orders_delivered_clean WHERE since_launch;",
        },
        {
            "metric": "Contribution Margin per Order (Night & Day)",
            "definition": "Net revenue after discounts and refunds, minus rider cost, packaging cost, and night store fixed cost (incl. zero-order store-nights).",
            "formula": "(SUM(0.22 * (Net GMV - Discount) + Delivery Fee - Rider Cost - Packaging) - Night Store Cost) / Delivered Orders",
            "source_tables": "orders.csv, cost_sheet.json, cost_rider_by_hour.csv, stores.csv",
            "methodology": "Night store cost cross-joins all 16 night-enabled stores with all 56 calendar nights (896 * Rs 2,300 = Rs 2,060,800).",
            "sql": "SELECT is_night, ROUND((SUM(net_revenue - rider_cost - packaging_cost) - CASE WHEN is_night THEN 2060800.0 ELSE 0 END) / COUNT(*), 2) AS cm_per_order FROM orders_delivered_clean WHERE since_launch GROUP BY is_night;",
        },
        {
            "metric": "Night Repeat Rate (%)",
            "definition": "Share of customers with >=1 delivered night order since launch who placed >=2 delivered night orders.",
            "formula": "(Customers with >=2 Night Orders / Customers with >=1 Night Order) * 100",
            "source_tables": "orders.csv",
            "methodology": "Aggregate delivered night orders since launch at customer_id grain.",
            "sql": "WITH c AS (SELECT customer_id, COUNT(*) AS n FROM orders_delivered_clean WHERE since_launch AND is_night GROUP BY 1) SELECT ROUND(SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END)*100.0/COUNT(*), 2) FROM c;",
        },
        {
            "metric": "Refund Rate (% of GMV)",
            "definition": "Absolute refunded GMV as a percentage of gross GMV on delivered orders since launch.",
            "formula": "(SUM(ABS(refund_gmv)) / SUM(gmv)) * 100",
            "source_tables": "orders.csv",
            "methodology": "Refunds linked to parent DELIVERED order via order_id; avoids double-counting duplicates.",
            "sql": "SELECT is_night, ROUND(SUM(refund_amount)*100.0/SUM(gmv), 2) AS refund_rate_pct FROM orders_delivered_clean WHERE since_launch GROUP BY is_night;",
        },
        {
            "metric": "Experiment Free-Delivery Lift (%)",
            "definition": "Relative percentage change in night orders per assigned user (Intent-to-Treat).",
            "formula": "((Treatment Orders/Assigned User - Control Orders/Assigned User) / Control Orders/Assigned User) * 100",
            "source_tables": "experiment_assignment.csv, orders.csv",
            "methodology": "Uses all 42,000 assigned users (21,098 treatment; 20,902 control) as denominator to preserve randomization.",
            "sql": "SELECT e.experiment_group, COUNT(o.order_id)*1.0/COUNT(DISTINCT e.customer_id) AS orders_per_user FROM raw_experiment_assignment e LEFT JOIN orders_delivered_clean o ON e.customer_id=o.customer_id AND o.since_launch AND o.is_night GROUP BY 1;",
        },
    ]
