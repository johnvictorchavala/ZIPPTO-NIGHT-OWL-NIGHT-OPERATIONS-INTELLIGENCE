"""Tests for the Dynamic Business Decision Engine covering positive,
negative, conflicting, missing evidence, and real dataset evaluation.
"""

from __future__ import annotations

from src.decision_engine import evaluate_entity_decision, evaluate_full_decision_centre
from src.etl import build_pipeline
from src.metrics import GlobalFilter, get_filtered_city_metrics, get_filtered_city_retention, get_filtered_night_day_metrics


def test_positive_evidence_recommends_continue():
    dec = evaluate_entity_decision(
        name="Profitable City",
        orders=5000,
        cm_per_order=32.0,
        total_cm=160000.0,
        repeat_rate_pct=78.0,
        ontime_pct=88.0,
        refund_rate_pct=1.2,
        aov=610.0,
        exp_stats={"control_users": 1000, "treatment_users": 1000, "lift_pct": 12.0, "welch_p_value": 0.001, "var_cm_per_user_treatment": 40.0, "var_cm_per_user_control": 30.0},
    )
    assert dec["decision"] == "Continue"
    assert dec["confidence"] == "High"
    assert dec["composite_score"] >= 65.0


def test_severe_negative_evidence_recommends_stop():
    dec = evaluate_entity_decision(
        name="Unsustainable City",
        orders=1200,
        cm_per_order=-75.0,
        total_cm=-90000.0,
        repeat_rate_pct=22.0,
        ontime_pct=58.0,
        refund_rate_pct=4.5,
        aov=320.0,
        exp_stats={"control_users": 1000, "treatment_users": 1000, "lift_pct": 1.0, "welch_p_value": 0.72, "var_cm_per_user_treatment": 10.0, "var_cm_per_user_control": 20.0},
    )
    assert dec["decision"] == "Stop"
    assert dec["composite_score"] < 42.0


def test_conflicting_evidence_negative_cm_strong_demand_recommends_modify():
    dec = evaluate_entity_decision(
        name="Conflicting City",
        orders=4000,
        cm_per_order=-12.0,
        total_cm=-48000.0,
        repeat_rate_pct=85.0,
        ontime_pct=82.0,
        refund_rate_pct=2.5,
        aov=475.0,
        rider_cost_per_order=58.0,
        store_cost_per_order=70.0,
        exp_stats={"control_users": 5000, "treatment_users": 5000, "lift_pct": 14.0, "welch_p_value": 1e-8, "var_cm_per_user_treatment": 25.0, "var_cm_per_user_control": 38.0},
    )
    assert dec["decision"] == "Modify"


def test_missing_and_zero_orders_handled_safely():
    dec = evaluate_entity_decision(
        name="Empty Slice",
        orders=0,
        cm_per_order=None,
        total_cm=None,
        repeat_rate_pct=None,
        ontime_pct=None,
        refund_rate_pct=None,
        aov=None,
        exp_stats=None,
    )
    assert dec["decision"] == "Modify"
    assert "Low" in dec["confidence"]


def test_real_dataset_decision_centre_evaluation():
    bundle = build_pipeline(force=False)
    gf = GlobalFilter()
    nd = get_filtered_night_day_metrics(gf)
    night_row = nd[nd["is_night"] == True].iloc[0].to_dict()
    city_night = get_filtered_city_metrics(gf)
    city_night = city_night[city_night["is_night"] == True]
    city_ret = get_filtered_city_retention(gf)

    res = evaluate_full_decision_centre(
        night_summary=night_row,
        city_night_df=city_night,
        city_ret_df=city_ret,
        overall_repeat_pct=bundle["questions_12"]["q8_night_repeat_rate_pct"],
        exp_stats=bundle["experiment"]["stats"],
    )
    assert res["overall"]["decision"] in {"Continue", "Modify", "Stop"}
    assert len(res["cities"]) == 4
    assert {c["entity"] for c in res["cities"]} == {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
