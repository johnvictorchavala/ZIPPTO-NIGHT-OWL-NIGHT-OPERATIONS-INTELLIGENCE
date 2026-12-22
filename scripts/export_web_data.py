"""Export exact, zero-approximation DuckDB analytical cubes for the static Vercel web app."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import ANALYTICS_JSON, REPORTS_DIR, RUN_METADATA_JSON, SQL_DIR
from src.data_loader import query_parquet
from src.forecast import generate_four_week_night_forecast
from src.metrics import (
    GlobalFilter,
    get_filtered_city_retention,
    get_night_user_daytime_comparison,
    get_store_level_performance,
    get_weekly_experiment_performance,
    get_weekly_night_cohorts,
)


def _df_records(df) -> list[dict]:
    out = df.copy()
    for col in out.columns:
        if str(out[col].dtype).startswith("datetime"):
            out[col] = out[col].dt.strftime("%Y-%m-%d")
    return json.loads(out.to_json(orient="records"))


def main() -> None:
    web_dir = ROOT / "web"
    data_out = web_dir / "data"
    data_out.mkdir(parents=True, exist_ok=True)

    bundle = json.loads(ANALYTICS_JSON.read_text(encoding="utf-8"))
    run_meta = json.loads(RUN_METADATA_JSON.read_text(encoding="utf-8")) if RUN_METADATA_JSON.exists() else {}

    # 1. Exact order cube: city x week_num x is_night x order_hour x experiment_group (post-launch)
    cube_orders = query_parquet("""
        SELECT
            city,
            (1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', order_date) / 7) AS INTEGER)) AS week_num,
            is_night,
            order_hour,
            COALESCE(experiment_group, 'unknown') AS experiment_group,
            COUNT(*) AS orders,
            ROUND(SUM(gmv), 2) AS gross_gmv,
            ROUND(SUM(refund_amount), 2) AS refunds,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(SUM(discount), 2) AS discounts,
            ROUND(SUM(delivery_fee), 2) AS delivery_fees,
            ROUND(SUM(net_revenue), 2) AS net_revenue,
            ROUND(SUM(rider_cost), 2) AS rider_cost,
            ROUND(SUM(packaging_cost), 2) AS packaging_cost,
            SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_count
        FROM orders
        WHERE since_launch = TRUE
        GROUP BY 1, 2, 3, 4, 5
        ORDER BY 1, 2, 3, 4, 5
    """)

    # 2. Exact store-night cube (includes zero-order store-nights)
    cube_store_nights = query_parquet("""
        SELECT
            city,
            (1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', night_date) / 7) AS INTEGER)) AS week_num,
            COUNT(*) AS store_nights,
            COUNT(DISTINCT store_id) AS night_stores,
            COUNT(DISTINCT night_date) AS op_nights,
            SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
            ROUND(SUM(store_night_cost), 2) AS store_night_cost
        FROM store_nights
        GROUP BY 1, 2
        ORDER BY 1, 2
    """)

    # 3. 16-week trend by city x week x is_night (for launch step-change chart)
    weekly_16w = query_parquet("""
        SELECT
            city,
            (1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', order_date) / 7) AS INTEGER)) AS week_num,
            is_night,
            COALESCE(experiment_group, 'unknown') AS experiment_group,
            COUNT(*) AS orders,
            ROUND(SUM(net_gmv), 2) AS net_gmv
        FROM orders
        GROUP BY 1, 2, 3, 4
        ORDER BY 2, 1, 3
    """)

    # 4. Daily post-launch trend by city x date x is_night
    daily_pl = query_parquet("""
        SELECT
            order_date,
            city,
            is_night,
            COUNT(*) AS orders,
            ROUND(SUM(net_gmv), 2) AS net_gmv
        FROM orders
        WHERE since_launch = TRUE
        GROUP BY 1, 2, 3
        ORDER BY 1, 2, 3
    """)

    # 5. Store-level night performance
    stores_df = get_store_level_performance(GlobalFilter())

    # 6. Retention, cohorts, daytime cross-shopping, weekly experiment
    city_ret = get_filtered_city_retention(GlobalFilter())
    cohorts = get_weekly_night_cohorts(GlobalFilter())
    daytime_raw = get_night_user_daytime_comparison(GlobalFilter())
    daytime_cmp = {
        "summary": _df_records(daytime_raw["summary"]),
        "p_value_orders": float(daytime_raw["p_value_orders"]),
        "p_value_aov": float(daytime_raw["p_value_aov"]),
    }
    wk_exp = get_weekly_experiment_performance()

    # 7. Exact 4-week Ridge demand forecast
    fc_raw = generate_four_week_night_forecast()
    fc_out = {}
    if not fc_raw.get("empty"):
        fc_out["network"] = {
            "history": _df_records(fc_raw["network"]["history"]),
            "forecast": _df_records(fc_raw["network"]["forecast"]),
            "metrics": fc_raw["network"]["metrics"],
        }
        fc_out["weekly_summary"] = _df_records(fc_raw["weekly_summary"])
        fc_out["city_summary"] = _df_records(fc_raw["city_summary"])
        fc_out["city_daily_forecast"] = _df_records(fc_raw["city_daily_forecast"])

    # 8. Real SQL scripts
    sql_scripts = []
    for p in sorted(SQL_DIR.glob("*.sql")):
        sql_scripts.append({"name": p.name, "sql": p.read_text(encoding="utf-8")})

    payload = {
        "bundle": bundle,
        "run_metadata": run_meta,
        "cube_orders": _df_records(cube_orders),
        "cube_store_nights": _df_records(cube_store_nights),
        "weekly_16w": _df_records(weekly_16w),
        "daily_post_launch": _df_records(daily_pl),
        "stores": _df_records(stores_df),
        "city_retention": _df_records(city_ret),
        "weekly_cohorts": _df_records(cohorts),
        "daytime_comparison": daytime_cmp,
        "weekly_experiment": _df_records(wk_exp),
        "forecast": fc_out,
        "sql_scripts": sql_scripts,
    }

    out_json = data_out / "dashboard_data.json"
    out_json.write_text(json.dumps(payload, separators=(",", ":"), default=str), encoding="utf-8")

    # Copy PDF report into web/ so Vercel serves it directly
    src_pdf = REPORTS_DIR / "final_report.pdf"
    if src_pdf.exists():
        shutil.copy2(src_pdf, web_dir / "final_report.pdf")

    print(f"Wrote {out_json} ({out_json.stat().st_size / 1024:.1f} KB)")
    print(f"cube_orders: {len(cube_orders)} rows | cube_store_nights: {len(cube_store_nights)} rows | sql: {len(sql_scripts)} scripts")
    print(f"forecast keys: {list(fc_out.keys())}")


if __name__ == "__main__":
    main()
