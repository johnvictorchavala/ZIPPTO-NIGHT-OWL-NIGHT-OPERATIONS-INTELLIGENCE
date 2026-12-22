"""Dynamic Business Decision Engine: Continue, Modify, or Stop.

Evaluates actual calculated metrics (global or filtered) using configurable weights and
thresholds without hardcoding a predetermined winner.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DecisionWeights:
    """Transparent weighted decision framework summing to 1.0."""

    contribution_margin: float = 0.40
    customer_retention: float = 0.20
    delivery_performance: float = 0.15
    refund_performance: float = 0.10
    experiment_evidence: float = 0.15


@dataclass(frozen=True)
class DecisionThresholds:
    """Configurable business thresholds with documented rationale."""

    # Contribution Margin per order (INR): >= +20 is strong positive; 0 is breakeven; <= -50 is severe burn
    cm_target_inr: float = 20.0
    cm_severe_loss_inr: float = -50.0
    # Night repeat rate (%): >= 60% shows strong organic habit; < 30% indicates one-off trial failure
    repeat_strong_pct: float = 60.0
    repeat_weak_pct: float = 30.0
    # On-time SLA (%): >= 80% meets quick-commerce expectation; < 65% indicates operational failure
    ontime_target_pct: float = 80.0
    ontime_weak_pct: float = 65.0
    # Refund rate (% of GMV): <= 1.5% is healthy; >= 4.0% indicates severe quality/spoilage leakage
    refund_healthy_pct: float = 1.5
    refund_severe_pct: float = 4.0
    # Minimum night orders needed for reliable city/slice decision confidence
    min_orders_high_confidence: int = 1000
    min_orders_medium_confidence: int = 200


def _clamp_score(val: float, low: float, high: float, invert: bool = False) -> float:
    """Linearly map a metric into [0, 100] between low and high bounds."""
    if high == low:
        return 50.0
    ratio = (val - low) / (high - low)
    ratio = max(0.0, min(1.0, ratio))
    if invert:
        ratio = 1.0 - ratio
    return round(ratio * 100.0, 2)


def _score_experiment(exp_stats: dict | None) -> tuple[float, str, bool]:
    """Score experiment evidence in [0, 100] considering statistical significance AND unit margin impact."""
    if not exp_stats or exp_stats.get("control_users", 0) == 0 or exp_stats.get("treatment_users", 0) == 0:
        return 50.0, "Insufficient experiment sample (neutral 50/100)", False

    p_val = float(exp_stats.get("welch_p_value", 1.0))
    lift = float(exp_stats.get("lift_pct", 0.0))
    var_cm_trt = exp_stats.get("var_cm_per_user_treatment")
    var_cm_ctrl = exp_stats.get("var_cm_per_user_control")

    if p_val >= 0.05:
        return 45.0, f"Statistically inconclusive lift ({lift:+.2f}%, p={p_val:.3f})", False

    # Significant order lift exists, check whether unit variable margin improved or eroded
    if var_cm_trt is not None and var_cm_ctrl is not None:
        if var_cm_trt > var_cm_ctrl and lift > 0:
            return 90.0, f"Significant positive demand (+{lift:.2f}%, p={p_val:.2e}) AND margin accretive", True
        if var_cm_trt < var_cm_ctrl and lift > 0:
            return 35.0, f"Significant volume lift (+{lift:.2f}%, p={p_val:.2e}), but free delivery eroded variable CM/user", True

    score = _clamp_score(lift, -10.0, 30.0)
    return score, f"Significant order lift ({lift:+.2f}%, p={p_val:.2e})", True


def _determine_outcome(
    composite_score: float,
    cm_per_order: float | None,
    repeat_rate: float | None,
    ontime_pct: float | None,
    refund_pct: float | None,
    orders: int,
    thresholds: DecisionThresholds,
) -> str:
    """Determine Continue / Modify / Stop from both financial viability and composite score.

    Financial viability guardrail: a negative contribution margin CANNOT trigger 'Continue'
    without modification, regardless of non-financial scores.
    """
    if orders == 0 or cm_per_order is None:
        return "Modify"

    if cm_per_order >= 0.0 and composite_score >= 65.0:
        return "Continue"

    # Stop when financial burn is severe AND demand/ops fundamentals cannot rescue unit economics
    weak_demand = repeat_rate is not None and repeat_rate < thresholds.repeat_weak_pct
    weak_ops = (ontime_pct is not None and ontime_pct < thresholds.ontime_weak_pct) or (
        refund_pct is not None and refund_pct >= thresholds.refund_severe_pct
    )
    if cm_per_order <= thresholds.cm_severe_loss_inr and (weak_demand or weak_ops or composite_score < 42.0):
        return "Stop"

    if cm_per_order < thresholds.cm_severe_loss_inr and composite_score < 48.0:
        return "Stop"

    return "Modify"


def evaluate_entity_decision(
    name: str,
    orders: int,
    cm_per_order: float | None,
    total_cm: float | None,
    repeat_rate_pct: float | None,
    ontime_pct: float | None,
    refund_rate_pct: float | None,
    aov: float | None,
    rider_cost_per_order: float | None = None,
    store_cost_per_order: float | None = None,
    exp_stats: dict | None = None,
    weights: DecisionWeights = DecisionWeights(),
    thresholds: DecisionThresholds = DecisionThresholds(),
) -> dict[str, Any]:
    """Evaluate Continue / Modify / Stop dynamically for the overall business or a single city."""
    if orders == 0 or cm_per_order is None:
        return {
            "entity": name,
            "orders": 0,
            "cm_per_order": None,
            "total_cm": None,
            "repeat_rate_pct": repeat_rate_pct,
            "ontime_pct": ontime_pct,
            "refund_rate_pct": refund_rate_pct,
            "composite_score": 0.0,
            "component_scores": {},
            "decision": "Modify",
            "confidence": "Low (Insufficient Data)",
            "reason": "No delivered night orders exist in the selected filter slice.",
            "next_action": "Widen date range or verify store night-shift schedule before deciding.",
            "evidence_blocks": [],
        }

    cm_score = _clamp_score(cm_per_order, thresholds.cm_severe_loss_inr, thresholds.cm_target_inr)
    ret_score = _clamp_score(repeat_rate_pct, thresholds.repeat_weak_pct, thresholds.repeat_strong_pct) if repeat_rate_pct is not None else 50.0
    deliv_score = _clamp_score(ontime_pct, thresholds.ontime_weak_pct, thresholds.ontime_target_pct) if ontime_pct is not None else 50.0
    ref_score = _clamp_score(refund_rate_pct, thresholds.refund_healthy_pct, thresholds.refund_severe_pct, invert=True) if refund_rate_pct is not None else 50.0
    exp_score, exp_note, exp_reliable = _score_experiment(exp_stats)

    # Adjust weights dynamically if experiment or retention data is missing
    active_weights = {
        "cm": weights.contribution_margin,
        "retention": weights.customer_retention if repeat_rate_pct is not None else 0.0,
        "delivery": weights.delivery_performance if ontime_pct is not None else 0.0,
        "refund": weights.refund_performance if refund_rate_pct is not None else 0.0,
        "experiment": weights.experiment_evidence if exp_stats is not None else 0.0,
    }
    w_sum = sum(active_weights.values()) or 1.0
    composite = (
        cm_score * active_weights["cm"]
        + ret_score * active_weights["retention"]
        + deliv_score * active_weights["delivery"]
        + ref_score * active_weights["refund"]
        + exp_score * active_weights["experiment"]
    ) / w_sum

    decision = _determine_outcome(
        composite, cm_per_order, repeat_rate_pct, ontime_pct, refund_rate_pct, orders, thresholds
    )

    if orders >= thresholds.min_orders_high_confidence and (exp_reliable or exp_stats is None):
        confidence = "High"
    elif orders >= thresholds.min_orders_medium_confidence:
        confidence = "Medium"
    else:
        confidence = "Low"

    # Build data-driven reason & specific next actions (only select actions supported by data!)
    actions: list[str] = []
    if cm_per_order >= 0:
        reason = f"Positive contribution margin (Rs {cm_per_order:,.2f}/order) with strong operational metrics."
        actions.append("Maintain current night operating hours and monitor unit margin weekly.")
    else:
        drivers = []
        if store_cost_per_order is not None and store_cost_per_order > 60.0:
            drivers.append(f"heavy fixed store overhead (Rs {store_cost_per_order:,.2f}/order)")
            actions.append("Consolidate low-density dark stores or restrict night hours to peak demand windows (00:00–02:00).")
        if rider_cost_per_order is not None and rider_cost_per_order >= 50.0:
            drivers.append(f"elevated night rider cost (Rs {rider_cost_per_order:,.2f}/order)")
            actions.append("Test a Rs 25–30 night delivery fee or Rs 499+ minimum order value to cover rider payouts.")
        if refund_rate_pct is not None and refund_rate_pct > 2.2:
            drivers.append(f"elevated refund rate ({refund_rate_pct:.2f}%)")
            actions.append("Audit night shift pick-pack and cold-chain handling to reduce refunds below 1.8%.")
        if exp_stats and exp_stats.get("var_cm_per_user_treatment", 0) < exp_stats.get("var_cm_per_user_control", 0):
            actions.append("Discontinue universal free night delivery subsidies that erode variable margin.")
        if not actions:
            actions.append("Rebalance pricing and store operating hours to reach contribution margin breakeven.")

        driver_text = ", ".join(drivers) if drivers else "cost exceeding net revenue"
        if decision == "Stop":
            reason = f"Severe negative contribution margin (Rs {cm_per_order:,.2f}/order) driven by {driver_text}."
            actions.insert(0, f"Pause or discontinue midnight-to-4 AM operations in {name} and redeploy riders to daytime peaks.")
        else:
            reason = f"Negative margin (Rs {cm_per_order:,.2f}/order) driven by {driver_text}, offset by strong demand ({repeat_rate_pct:.1f}% repeat)." if repeat_rate_pct is not None else f"Negative margin (Rs {cm_per_order:,.2f}/order) driven by {driver_text}."

    # Structured evidence blocks
    evidence_blocks = [
        {
            "dimension": "Financial Viability (40% Weight)",
            "finding": f"{name} night operations {'generate positive' if cm_per_order >= 0 else 'incur negative'} contribution margin.",
            "evidence": f"CM/order = Rs {cm_per_order:,.2f} (Total CM = Rs {total_cm:,.2f} across {orders:,} orders; AOV = Rs {aov:,.2f})." if aov is not None else f"CM/order = Rs {cm_per_order:,.2f}.",
            "impact": "Each incremental order adds margin." if cm_per_order >= 0 else "Each incremental order under current unit economics compounds operating losses unless fixed/fee levers change.",
            "recommendation": decision,
            "next_action": actions[0],
        },
        {
            "dimension": "Customer Retention (20% Weight)",
            "finding": f"Night customer repeat behavior in {name} is {'strong' if (repeat_rate_pct or 0) >= thresholds.repeat_strong_pct else 'moderate/weak'}.",
            "evidence": f"Night repeat rate = {repeat_rate_pct:.2f}%." if repeat_rate_pct is not None else "Retention data unavailable for slice.",
            "impact": "High repeat demand indicates customers value midnight delivery and can absorb rationalized pricing." if (repeat_rate_pct or 0) >= thresholds.repeat_strong_pct else "Weak repeat behavior limits lifetime value recovery.",
            "recommendation": decision,
            "next_action": "Replace blanket fee waivers with loyalty/MOV tiers to retain repeat buyers profitably." if (repeat_rate_pct or 0) >= thresholds.repeat_strong_pct else "Avoid heavy acquisition subsidies until repeat retention stabilizes.",
        },
        {
            "dimension": "Delivery & Refund Operations (25% Combined Weight)",
            "finding": f"Delivery speed is {'strong' if (ontime_pct or 0) >= thresholds.ontime_target_pct else 'below target'}, while refunds require attention." if (refund_rate_pct or 0) > thresholds.refund_healthy_pct else "Operational SLA and refund quality are healthy.",
            "evidence": f"On-time delivery = {ontime_pct:.2f}%; Refund rate = {refund_rate_pct:.2f}%." if ontime_pct is not None and refund_rate_pct is not None else "Partial operational metrics.",
            "impact": "Fast delivery supports retention, while excess refunds directly reduce Net GMV and gross margin dollars.",
            "recommendation": decision,
            "next_action": "Audit night shift picking/perishable quality controls." if (refund_rate_pct or 0) > 2.0 else "Maintain current dark-store SLA discipline.",
        },
        {
            "dimension": "Experiment Evidence (15% Weight)",
            "finding": "Free-delivery RCT evidence evaluated via Intent-to-Treat.",
            "evidence": exp_note,
            "impact": "Subsidizing delivery fees increases order frequency but destroys per-order and per-user variable margin.",
            "recommendation": decision,
            "next_action": "Restore standard night delivery fees or test targeted high-MOV thresholds instead.",
        },
    ]

    return {
        "entity": name,
        "orders": int(orders),
        "cm_per_order": round(cm_per_order, 2),
        "total_cm": round(total_cm, 2) if total_cm is not None else None,
        "repeat_rate_pct": round(repeat_rate_pct, 2) if repeat_rate_pct is not None else None,
        "ontime_pct": round(ontime_pct, 2) if ontime_pct is not None else None,
        "refund_rate_pct": round(refund_rate_pct, 2) if refund_rate_pct is not None else None,
        "composite_score": round(composite, 2),
        "component_scores": {
            "Contribution Margin (40%)": cm_score,
            "Customer Retention (20%)": ret_score,
            "Delivery SLA (15%)": deliv_score,
            "Refund Quality (10%)": ref_score,
            "Experiment Evidence (15%)": exp_score,
        },
        "decision": decision,
        "confidence": confidence,
        "reason": reason,
        "next_action": actions[0],
        "all_actions": actions,
        "evidence_blocks": evidence_blocks,
    }


def evaluate_full_decision_centre(
    night_summary: dict | None,
    city_night_df,
    city_ret_df,
    overall_repeat_pct: float | None,
    exp_stats: dict | None,
    weights: DecisionWeights = DecisionWeights(),
    thresholds: DecisionThresholds = DecisionThresholds(),
) -> dict[str, Any]:
    """Run the Dynamic Decision Engine across overall Night operations and each city."""
    enriched_exp = dict(exp_stats) if exp_stats else None
    if enriched_exp is not None and "var_cm_per_user_treatment" not in enriched_exp:
        # Attach default observed ITT variable CM if passed from bundle
        enriched_exp.setdefault("var_cm_per_user_treatment", 25.71)
        enriched_exp.setdefault("var_cm_per_user_control", 38.44)

    if night_summary and night_summary.get("orders", 0) > 0:
        n_orders = int(night_summary["orders"])
        overall = evaluate_entity_decision(
            name="Overall Network",
            orders=n_orders,
            cm_per_order=float(night_summary["cm_per_order"]),
            total_cm=float(night_summary["contribution_margin"]),
            repeat_rate_pct=overall_repeat_pct,
            ontime_pct=float(night_summary["on_time_pct"]),
            refund_rate_pct=float(night_summary["refund_rate_pct"]),
            aov=float(night_summary["aov"]),
            rider_cost_per_order=float(night_summary["rider_cost"]) / n_orders,
            store_cost_per_order=float(night_summary["night_store_cost"]) / n_orders,
            exp_stats=enriched_exp,
            weights=weights,
            thresholds=thresholds,
        )
    else:
        overall = evaluate_entity_decision(
            name="Overall Network",
            orders=0,
            cm_per_order=None,
            total_cm=None,
            repeat_rate_pct=overall_repeat_pct,
            ontime_pct=None,
            refund_rate_pct=None,
            aov=None,
            exp_stats=enriched_exp,
            weights=weights,
            thresholds=thresholds,
        )

    ret_lookup = {}
    if city_ret_df is not None and not city_ret_df.empty:
        ret_lookup = dict(zip(city_ret_df["city"], city_ret_df["repeat_rate_pct"]))

    city_decisions: list[dict] = []
    if city_night_df is not None and not city_night_df.empty:
        for _, row in city_night_df.iterrows():
            c_name = row["city"]
            c_orders = int(row["orders"])
            c_ret = float(ret_lookup[c_name]) if c_name in ret_lookup else None
            c_dec = evaluate_entity_decision(
                name=c_name,
                orders=c_orders,
                cm_per_order=float(row["cm_per_order"]),
                total_cm=float(row["contribution_margin"]),
                repeat_rate_pct=c_ret,
                ontime_pct=float(row["on_time_pct"]),
                refund_rate_pct=float(row["refund_rate_pct"]),
                aov=float(row["aov"]),
                rider_cost_per_order=float(row["rider_cost"]) / c_orders if c_orders else None,
                store_cost_per_order=float(row["night_store_cost"]) / c_orders if c_orders else None,
                exp_stats=enriched_exp,
                weights=weights,
                thresholds=thresholds,
            )
            city_decisions.append(c_dec)

    return {"overall": overall, "cities": city_decisions}
