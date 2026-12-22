"""Profitability calculations and hypothetical scenario simulation engine."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScenarioInputs:
    """Hypothetical CFO levers for night delivery simulation."""

    delivery_fee_inr: float
    rider_cost_inr: float
    store_cost_per_night_inr: float
    packaging_cost_inr: float
    night_stores_open: int
    operating_nights: int
    order_volume_multiplier: float
    aov_multiplier: float
    active_cities_count: int = 4


def simulate_hypothetical_night_scenario(baseline_night: dict, inputs: ScenarioInputs) -> dict:
    """Compute HYPOTHETICAL night P&L under adjusted operational levers.

    Strictly separate from historical actuals: all outputs carry `is_hypothetical=True`.
    """
    base_orders = float(baseline_night.get("orders", 0))
    if base_orders <= 0:
        return {
            "is_hypothetical": True,
            "projected_orders": 0,
            "projected_net_gmv": 0.0,
            "projected_net_revenue": 0.0,
            "projected_rider_cost": 0.0,
            "projected_packaging_cost": 0.0,
            "projected_store_cost": 0.0,
            "projected_cm": 0.0,
            "projected_cm_per_order": 0.0,
            "delta_vs_baseline_cm": 0.0,
        }

    proj_orders = base_orders * inputs.order_volume_multiplier
    base_net_gmv_per_order = float(baseline_night["net_gmv"]) / base_orders
    base_disc_per_order = float(baseline_night["total_discounts"]) / base_orders

    proj_net_gmv = proj_orders * base_net_gmv_per_order * inputs.aov_multiplier
    proj_discounts = proj_orders * base_disc_per_order * inputs.aov_multiplier
    proj_delivery_fees = proj_orders * inputs.delivery_fee_inr

    proj_net_revenue = 0.22 * (proj_net_gmv - proj_discounts) + proj_delivery_fees
    proj_rider_cost = proj_orders * inputs.rider_cost_inr
    proj_pack_cost = proj_orders * inputs.packaging_cost_inr
    proj_store_cost = inputs.night_stores_open * inputs.operating_nights * inputs.store_cost_per_night_inr

    proj_cm = proj_net_revenue - proj_rider_cost - proj_pack_cost - proj_store_cost
    proj_cm_per_order = proj_cm / proj_orders if proj_orders > 0 else 0.0

    return {
        "is_hypothetical": True,
        "projected_orders": int(round(proj_orders)),
        "projected_net_gmv": round(proj_net_gmv, 2),
        "projected_net_revenue": round(proj_net_revenue, 2),
        "projected_rider_cost": round(proj_rider_cost, 2),
        "projected_packaging_cost": round(proj_pack_cost, 2),
        "projected_store_cost": round(proj_store_cost, 2),
        "projected_cm": round(proj_cm, 2),
        "projected_cm_per_order": round(proj_cm_per_order, 2),
        "delta_vs_baseline_cm": round(proj_cm - float(baseline_night["contribution_margin"]), 2),
    }
