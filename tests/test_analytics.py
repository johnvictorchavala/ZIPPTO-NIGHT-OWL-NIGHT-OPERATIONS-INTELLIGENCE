"""Comprehensive automated validation tests covering data engineering,
SQL/Parquet integrity, financial formulas, zero-order store-nights,
experiment denominators, forecast metrics, compliance checks, and AI analyst.
"""

from __future__ import annotations

import math

from src.ai_analyst import answer_question
from src.compliance import run_assessment_readiness_checks
from src.data_loader import query_parquet
from src.etl import build_pipeline
from src.forecast import generate_four_week_night_forecast
from src.insight_generator import generate_structured_insights
from src.metrics import (
    GlobalFilter,
    execute_sql_inspector,
    fit_night_repeat_driver_model,
    get_filtered_city_metrics,
    get_filtered_night_day_metrics,
    get_masked_orders_page,
    get_night_city_hour_matrix,
    get_night_user_daytime_comparison,
    get_retention_details,
    get_store_level_performance,
    get_weekly_experiment_performance,
    get_weekly_night_cohorts,
)
from src.profitability import ScenarioInputs, simulate_hypothetical_night_scenario
from src.validation import run_validation_scorecard


def test_duplicate_handling_and_join_duplication():
    bundle = build_pipeline(force=False)
    q12 = bundle["questions_12"]
    funnel = bundle["funnel"]

    assert funnel["raw_rows"] == 340249
    assert q12["q10_duplicates_removed"] == 3702
    assert q12["q1_delivered_orders"] == 316981

    row = query_parquet("SELECT COUNT(*) AS cnt, COUNT(DISTINCT order_id) AS uq FROM orders").iloc[0]
    assert int(row["cnt"]) == 316981
    assert int(row["uq"]) == 316981


def test_timezone_conversion_and_night_day_boundaries():
    bundle = build_pipeline(force=False)
    assert bundle["questions_12"]["q11_utc_raw_rows"] == 102224

    hrs = query_parquet("SELECT DISTINCT order_hour, is_night FROM orders ORDER BY order_hour")
    assert sorted(hrs.loc[hrs["is_night"] == True, "order_hour"].tolist()) == [0, 1, 2, 3]
    assert 4 not in hrs["order_hour"].tolist()
    assert 5 not in hrs["order_hour"].tolist()

    pre_night = int(query_parquet("SELECT COUNT(*) FROM orders WHERE NOT since_launch AND is_night").iloc[0, 0])
    assert pre_night == 0


def test_refund_discount_and_contribution_margin_formulas():
    bundle = build_pipeline(force=False)
    night = [r for r in bundle["night_vs_day"] if r["is_night"]][0]
    day = [r for r in bundle["night_vs_day"] if not r["is_night"]][0]
    audit = bundle["store_night_audit"]

    assert int(audit["total_night_enabled_store_nights"]) == 896
    assert math.isclose(audit["total_night_store_cost"], 2060800.0, abs_tol=0.01)

    chk = query_parquet("""
        SELECT SUM(gmv) AS gross_gmv, SUM(refund_amount) AS refunds, SUM(net_gmv) AS net_gmv,
               SUM(discount) AS disc, SUM(delivery_fee) AS del_fee, SUM(net_revenue) AS net_rev
        FROM orders WHERE since_launch AND is_night
    """).iloc[0]
    expected_net_rev = 0.22 * (float(chk["net_gmv"]) - float(chk["disc"])) + float(chk["del_fee"])
    assert math.isclose(float(chk["net_rev"]), expected_net_rev, abs_tol=0.05)
    assert math.isclose(float(chk["net_gmv"]), float(chk["gross_gmv"]) - float(chk["refunds"]), abs_tol=0.05)

    assert math.isclose(night["contribution_margin_per_order"], -24.36, abs_tol=0.01)
    assert math.isclose(day["contribution_margin_per_order"], 94.88, abs_tol=0.01)


def test_city_heatmap_cohorts_and_global_filters():
    gf = GlobalFilter()
    hm = get_night_city_hour_matrix(gf)
    assert len(hm) == 16  # 4 cities * 4 night hours

    cohorts = get_weekly_night_cohorts(gf)
    assert not cohorts.empty

    day_cmp = get_night_user_daytime_comparison(gf)
    assert len(day_cmp["summary"]) == 2

    # Week + Hour Band + Experiment Group filters
    sub_gf = GlobalFilter(cities=("Bengaluru",), weeks=(9, 10), hour_band="00:00–01:59 (Early Night)", experiment_group="control")
    sub_nd = get_filtered_night_day_metrics(sub_gf)
    assert len(sub_nd) == 1
    assert bool(sub_nd.iloc[0]["is_night"]) is True


def test_customer_aggregation_and_experiment_deep_dive():
    bundle = build_pipeline(force=False)
    q12 = bundle["questions_12"]
    exp = bundle["experiment"]["stats"]

    assert math.isclose(q12["q8_night_repeat_rate_pct"], 85.72, abs_tol=0.01)
    ret = get_retention_details(GlobalFilter())
    assert int(ret["summary"]["night_customers"]) == 8968
    assert int(ret["summary"]["repeat_customers"]) == 7687

    assert exp["treatment_users"] == 21098
    assert exp["control_users"] == 20902
    assert math.isclose(exp["lift_pct"], 14.855, abs_tol=0.01)

    wk_exp = get_weekly_experiment_performance()
    assert len(wk_exp) == 16  # 8 weeks * 2 arms


def test_four_week_forecast_and_compliance_checker():
    bundle = build_pipeline(force=False)
    fc = generate_four_week_night_forecast()
    assert not fc["empty"]
    assert len(fc["network"]["forecast"]) == 28
    assert len(fc["city_summary"]) == 4
    assert fc["network"]["metrics"]["mape_pct"] < 25.0

    comp = run_assessment_readiness_checks(bundle)
    assert len(comp["rubric"]) == 7
    assert all(r["status"] == "Completed" for r in comp["rubric"])


def test_validation_scorecard_sql_inspector_simulator_and_ai():
    bundle = build_pipeline(force=False)
    scorecard = run_validation_scorecard()
    assert len(scorecard) == 9
    assert all(c["passed"] for c in scorecard)

    sql_res = execute_sql_inspector("11_final_12_questions.sql")
    assert len(sql_res) == 12
    assert all(r["status"] == "SUCCESS" for r in sql_res)

    masked_df, total = get_masked_orders_page(GlobalFilter(), page=1, page_size=20)
    assert total == 173726
    assert all("****" in str(cid) for cid in masked_df["masked_customer_id"])

    night = [r for r in bundle["night_vs_day"] if r["is_night"]][0]
    proj = simulate_hypothetical_night_scenario(
        night,
        ScenarioInputs(25.0, 58.0, 2300.0, 7.0, 8, 56, 1.0, 1.1),
    )
    assert proj["is_hypothetical"] is True
    assert proj["projected_cm"] > night["contribution_margin"]

    assert len(generate_structured_insights(GlobalFilter(), bundle)) == 7
    assert len(fit_night_repeat_driver_model()) == 5

    ans_hr = answer_question("Which night hours perform best?", bundle)
    assert "00:00" in ans_hr["answer"] and ans_hr["sql"]
    ans_oos = answer_question("What is the SKU margin on milk?", bundle)
    assert "Disclaimer" in ans_oos["answer"]
