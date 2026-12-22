"""Exact DuckDB-backed Scenario Calculation Engine & Dynamic Result Explainer.

Pure Python module (zero Streamlit imports) separating financial calculation,
input validation, driver attribution, PDF export, and plain-language business
explanation from the UI layer.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import math
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.data_loader import query_parquet

OPERATING_HOURS_OPTIONS = [
    "Night (00:00–04:00 IST)",
    "Early Night (00:00–01:59 IST)",
    "Late Night (02:00–03:59 IST)",
    "Day (06:00–23:59 IST)",
    "All Operating Hours (00:00–23:59 IST)",
]

GROSS_MARGIN_RATE = 0.22
IST_TZ = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class ScenarioParams:
    """User-selected filters and hypothetical cost/demand levers."""

    cities: tuple[str, ...]
    date_start: str
    date_end: str
    weeks: tuple[int, ...] = ()
    operating_hours: str = "Night (00:00–04:00 IST)"
    experiment_group: str = "All"
    stores: tuple[str, ...] = ()
    customer_segment: str = "All"
    # Hypothetical operational & pricing levers (None = keep actual historical slice average)
    delivery_fee_inr: float | None = None
    rider_cost_inr: float | None = None
    packaging_cost_inr: float | None = None
    store_cost_per_night_inr: float | None = None
    night_stores_per_city: int | None = None
    mov_target_inr: float = 0.0
    aov_change_pct: float = 0.0
    demand_change_pct: float = 0.0
    prorate_store_cost_for_partial_night: bool = True
    is_hypothetical_mode: bool = True

    def signature(self) -> str:
        """Deterministic hash of all inputs to detect stale results."""
        payload = json.dumps(asdict(self), sort_keys=True, default=str)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _safe_int(val: Any) -> int:
    if val is None or pd.isna(val):
        return 0
    return int(val)


def _safe_float(val: Any) -> float:
    if val is None or pd.isna(val):
        return 0.0
    return float(val)


def _escape_sql_list(items: tuple[str, ...] | list[str]) -> str:
    return ", ".join("'" + str(x).replace("'", "''") + "'" for x in items)


def _hours_sql_predicate(operating_hours: str, alias: str = "") -> tuple[str | None, float, bool]:
    """Return (SQL condition, night store-cost hour factor, includes_night)."""
    p = f"{alias}." if alias else ""
    if operating_hours == "Night (00:00–04:00 IST)":
        return f"{p}is_night = TRUE", 1.0, True
    if operating_hours == "Early Night (00:00–01:59 IST)":
        return f"{p}order_hour IN (0, 1)", 0.5, True
    if operating_hours == "Late Night (02:00–03:59 IST)":
        return f"{p}order_hour IN (2, 3)", 0.5, True
    if operating_hours == "Day (06:00–23:59 IST)":
        return f"{p}is_night = FALSE", 0.0, False
    # All Operating Hours
    return None, 1.0, True


def validate_scenario_params(params: ScenarioParams) -> list[str]:
    """Validate user inputs before executing DuckDB queries."""
    errors: list[str] = []
    if not params.cities:
        errors.append("Select at least one city before clicking Show Results.")
    try:
        d_start = datetime.strptime(params.date_start, "%Y-%m-%d").date()
        d_end = datetime.strptime(params.date_end, "%Y-%m-%d").date()
        if d_start > d_end:
            errors.append(f"Start date ({params.date_start}) cannot be after end date ({params.date_end}).")
    except ValueError:
        errors.append("Invalid date format. Please pick valid start and end dates.")

    if params.operating_hours not in OPERATING_HOURS_OPTIONS:
        errors.append(f"Unsupported operating hours selection: {params.operating_hours}.")

    numeric_checks = [
        ("Delivery fee", params.delivery_fee_inr, 0.0, 200.0),
        ("Rider cost", params.rider_cost_inr, 0.0, 300.0),
        ("Packaging cost", params.packaging_cost_inr, 0.0, 100.0),
        ("Store operating cost", params.store_cost_per_night_inr, 0.0, 25000.0),
    ]
    for label, val, low, high in numeric_checks:
        if val is not None:
            if not math.isfinite(val):
                errors.append(f"{label} must be a finite number.")
            elif val < low or val > high:
                errors.append(f"{label} (₹{val:,.2f}) must be between ₹{low:,.0f} and ₹{high:,.0f}.")

    if params.night_stores_per_city is not None and (params.night_stores_per_city < 0 or params.night_stores_per_city > 10):
        errors.append("Night stores open per city must be between 0 and 10.")

    if not math.isfinite(params.aov_change_pct) or params.aov_change_pct < -80.0 or params.aov_change_pct > 200.0:
        errors.append("Assumed AOV change (%) must be between -80% and +200%.")

    if not math.isfinite(params.demand_change_pct) or params.demand_change_pct < -95.0 or params.demand_change_pct > 300.0:
        errors.append("Demand volume change (%) must be between -95% and +300%.")

    if not math.isfinite(params.mov_target_inr) or params.mov_target_inr < 0.0 or params.mov_target_inr > 5000.0:
        errors.append("Minimum order value (MOV) must be between ₹0 and ₹5,000.")

    return errors


def _build_where_orders(params: ScenarioParams) -> tuple[str, float, bool]:
    clauses = ["since_launch = TRUE"]
    clauses.append(f"city IN ({_escape_sql_list(params.cities)})")
    clauses.append(f"order_date >= DATE '{params.date_start}'")
    clauses.append(f"order_date <= DATE '{params.date_end}'")
    if params.weeks:
        wk_expr = "(1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', order_date) / 7) AS INTEGER))"
        wk_list = ", ".join(str(int(w)) for w in params.weeks)
        clauses.append(f"{wk_expr} IN ({wk_list})")
    hr_cond, hr_factor, includes_night = _hours_sql_predicate(params.operating_hours)
    if hr_cond:
        clauses.append(hr_cond)
    if params.experiment_group in ("free_delivery", "control"):
        clauses.append(f"experiment_group = '{params.experiment_group}'")
    if params.stores:
        clauses.append(f"store_id IN ({_escape_sql_list(params.stores)})")
    if params.customer_segment == "Free Delivery Arm":
        clauses.append("experiment_group = 'free_delivery'")
    elif params.customer_segment == "Control Arm":
        clauses.append("experiment_group = 'control'")
    elif params.customer_segment in ("Repeat (2+ Night Orders)", "One-Time (1 Night Order)"):
        op = ">= 2" if "Repeat" in params.customer_segment else "= 1"
        clauses.append(
            f"customer_id IN (SELECT customer_id FROM orders WHERE since_launch AND is_night GROUP BY customer_id HAVING COUNT(*) {op})"
        )
    return "WHERE " + " AND ".join(clauses), hr_factor, includes_night


def _repeat_metric_label(operating_hours: str) -> str:
    if operating_hours in ("Night (00:00–04:00 IST)", "Early Night (00:00–01:59 IST)", "Late Night (02:00–03:59 IST)"):
        return "Night Repeat Rate"
    if operating_hours == "Day (06:00–23:59 IST)":
        return "Day Repeat Rate"
    return "Active-Window Repeat Rate"


def _build_where_store_nights(params: ScenarioParams) -> str:
    clauses = [
        f"city IN ({_escape_sql_list(params.cities)})",
        f"night_date >= DATE '{params.date_start}'",
        f"night_date <= DATE '{params.date_end}'",
    ]
    if params.weeks:
        wk_expr = "(1 + CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', night_date) / 7) AS INTEGER))"
        wk_list = ", ".join(str(int(w)) for w in params.weeks)
        clauses.append(f"{wk_expr} IN ({wk_list})")
    if params.stores:
        clauses.append(f"store_id IN ({_escape_sql_list(params.stores)})")
    return "WHERE " + " AND ".join(clauses)


def get_exact_scenario_baseline(params: ScenarioParams) -> dict[str, Any]:
    """Query DuckDB for exact historical actuals matching the user's selected slice."""
    where_o, hr_factor, includes_night = _build_where_orders(params)
    where_sn = _build_where_store_nights(params)
    effective_hr_factor = hr_factor if params.prorate_store_cost_for_partial_night else (1.0 if includes_night else 0.0)

    summary_sql = f"""
        WITH sn AS (
            SELECT
                COUNT(*) AS store_nights,
                COUNT(DISTINCT night_date) AS operating_nights,
                COUNT(DISTINCT store_id) AS night_stores_active,
                COALESCE(SUM(night_orders = 0), 0) AS zero_order_store_nights,
                COALESCE(SUM(store_night_cost), 0.0) * {effective_hr_factor} AS night_store_cost
            FROM store_nights
            {where_sn}
        ),
        ord AS (
            SELECT
                COUNT(*) AS orders,
                COALESCE(SUM(gmv), 0.0) AS gross_gmv,
                COALESCE(SUM(refund_amount), 0.0) AS refunds,
                COALESCE(SUM(net_gmv), 0.0) AS net_gmv,
                COALESCE(SUM(discount), 0.0) AS discounts,
                COALESCE(SUM(delivery_fee), 0.0) AS delivery_fees,
                COALESCE(SUM(net_revenue), 0.0) AS net_revenue,
                COALESCE(SUM(rider_cost), 0.0) AS rider_cost,
                COALESCE(SUM(packaging_cost), 0.0) AS packaging_cost,
                COALESCE(AVG(gmv), 0.0) AS aov,
                COALESCE(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0, 0.0) AS on_time_pct,
                COALESCE(SUM(refund_amount) * 100.0 / NULLIF(SUM(gmv), 0), 0.0) AS refund_rate_pct
            FROM orders
            {where_o}
        ),
        ret AS (
            SELECT
                COUNT(*) AS active_customers,
                COALESCE(SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END), 0) AS repeat_customers,
                COALESCE(SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0), 0.0) AS repeat_rate_pct
            FROM (
                SELECT customer_id, COUNT(*) AS cnt
                FROM orders
                {where_o}
                GROUP BY customer_id
            ) c
        )
        SELECT
            ord.*,
            sn.store_nights,
            sn.operating_nights,
            sn.night_stores_active,
            sn.zero_order_store_nights,
            sn.night_store_cost,
            ret.active_customers,
            ret.repeat_customers,
            ret.repeat_rate_pct
        FROM ord, sn, ret
    """.strip()

    row = query_parquet(summary_sql).iloc[0].to_dict()
    orders_cnt = _safe_int(row["orders"])
    store_cost = _safe_float(row["night_store_cost"]) if includes_night else 0.0
    rider_cost = _safe_float(row["rider_cost"])
    pack_cost = _safe_float(row["packaging_cost"])
    net_rev = _safe_float(row["net_revenue"])
    total_costs = rider_cost + pack_cost + store_cost
    var_cm = net_rev - rider_cost - pack_cost
    cm = net_rev - total_costs
    fixed_unallocated = bool(
        includes_night
        and (params.experiment_group in ("free_delivery", "control") or params.customer_segment != "All")
    )

    city_sql = f"""
        WITH sn_c AS (
            SELECT
                city,
                COUNT(*) AS store_nights,
                COUNT(DISTINCT store_id) AS night_stores,
                COUNT(DISTINCT night_date) AS op_nights,
                COALESCE(SUM(store_night_cost), 0.0) * {effective_hr_factor} AS night_store_cost
            FROM store_nights
            {where_sn}
            GROUP BY city
        ),
        ord_c AS (
            SELECT
                city,
                COUNT(*) AS orders,
                ROUND(SUM(gmv), 2) AS gross_gmv,
                ROUND(SUM(refund_amount), 2) AS refunds,
                ROUND(SUM(net_gmv), 2) AS net_gmv,
                ROUND(SUM(discount), 2) AS discounts,
                ROUND(SUM(delivery_fee), 2) AS delivery_fees,
                ROUND(SUM(net_revenue), 2) AS net_revenue,
                ROUND(SUM(rider_cost), 2) AS rider_cost,
                ROUND(SUM(packaging_cost), 2) AS packaging_cost,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS on_time_pct,
                ROUND(SUM(refund_amount) * 100.0 / NULLIF(SUM(gmv), 0), 2) AS refund_rate_pct
            FROM orders
            {where_o}
            GROUP BY city
        )
        SELECT
            o.city,
            o.orders,
            o.gross_gmv,
            o.refunds,
            o.net_gmv,
            o.discounts,
            o.delivery_fees,
            o.net_revenue,
            o.rider_cost,
            o.packaging_cost,
            CASE WHEN {str(includes_night).upper()} THEN COALESCE(s.night_store_cost, 0.0) ELSE 0.0 END AS store_cost,
            COALESCE(s.store_nights, 0) AS store_nights,
            COALESCE(s.night_stores, 0) AS night_stores,
            COALESCE(s.op_nights, 0) AS op_nights,
            o.aov,
            o.on_time_pct,
            o.refund_rate_pct,
            ROUND(o.net_revenue - o.rider_cost - o.packaging_cost - CASE WHEN {str(includes_night).upper()} THEN COALESCE(s.night_store_cost, 0.0) ELSE 0.0 END, 2) AS contribution_margin,
            ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - CASE WHEN {str(includes_night).upper()} THEN COALESCE(s.night_store_cost, 0.0) ELSE 0.0 END) / NULLIF(o.orders, 0), 2) AS cm_per_order
        FROM ord_c o
        LEFT JOIN sn_c s ON o.city = s.city
        ORDER BY contribution_margin ASC
    """.strip()

    by_city = query_parquet(city_sql)

    return {
        "orders": orders_cnt,
        "gross_gmv": _safe_float(row["gross_gmv"]),
        "refunds": _safe_float(row["refunds"]),
        "net_gmv": _safe_float(row["net_gmv"]),
        "discounts": _safe_float(row["discounts"]),
        "delivery_fees": _safe_float(row["delivery_fees"]),
        "net_revenue": net_rev,
        "rider_cost": rider_cost,
        "packaging_cost": pack_cost,
        "store_cost": store_cost,
        "total_operating_costs": total_costs,
        "var_cm": var_cm,
        "var_cm_per_order": (var_cm / orders_cnt) if orders_cnt > 0 else 0.0,
        "contribution_margin": cm,
        "cm_per_order": (cm / orders_cnt) if orders_cnt > 0 else 0.0,
        "fixed_store_cost_is_unallocated": fixed_unallocated,
        "repeat_metric_label": _repeat_metric_label(params.operating_hours),
        "aov": _safe_float(row["aov"]),
        "on_time_pct": _safe_float(row["on_time_pct"]),
        "refund_rate_pct": _safe_float(row["refund_rate_pct"]),
        "active_customers": _safe_int(row["active_customers"]),
        "repeat_customers": _safe_int(row["repeat_customers"]),
        "repeat_rate_pct": _safe_float(row["repeat_rate_pct"]),
        "store_nights": _safe_int(row["store_nights"]),
        "operating_nights": _safe_int(row["operating_nights"]),
        "night_stores_active": _safe_int(row["night_stores_active"]),
        "zero_order_store_nights": _safe_int(row["zero_order_store_nights"]),
        "includes_night": includes_night,
        "effective_hr_factor": effective_hr_factor,
        "avg_delivery_fee": (_safe_float(row["delivery_fees"]) / orders_cnt) if orders_cnt > 0 else 0.0,
        "avg_rider_cost": (rider_cost / orders_cnt) if orders_cnt > 0 else 0.0,
        "avg_packaging_cost": (pack_cost / orders_cnt) if orders_cnt > 0 else 0.0,
        "avg_store_cost_per_store_night": (
            (store_cost / (_safe_int(row["store_nights"]) * effective_hr_factor))
            if includes_night and _safe_int(row["store_nights"]) > 0 and effective_hr_factor > 0
            else 0.0
        ),
        "sql_used": summary_sql,
        "city_sql_used": city_sql,
        "supporting_by_city": by_city,
    }


def _compute_driver_bridge(base: dict[str, Any], proj: dict[str, Any], params: ScenarioParams) -> list[dict[str, Any]]:
    """Exact sequential attribution bridge summing strictly to (proj.CM - base.CM)."""
    b_ord = float(base["orders"])
    p_ord = float(proj["orders"])

    b_goods_margin_ord = GROSS_MARGIN_RATE * (base["net_gmv"] - base["discounts"]) / b_ord
    p_goods_margin_ord = GROSS_MARGIN_RATE * (proj["net_gmv"] - proj["discounts"]) / p_ord if p_ord > 0 else b_goods_margin_ord
    b_fee_ord = base["delivery_fees"] / b_ord
    p_fee_ord = proj["delivery_fees"] / p_ord if p_ord > 0 else b_fee_ord
    b_rider_ord = base["rider_cost"] / b_ord
    p_rider_ord = proj["rider_cost"] / p_ord if p_ord > 0 else b_rider_ord
    b_pack_ord = base["packaging_cost"] / b_ord
    p_pack_ord = proj["packaging_cost"] / p_ord if p_ord > 0 else b_pack_ord

    b_var_cm_ord = b_goods_margin_ord + b_fee_ord - b_rider_ord - b_pack_ord

    # Sequential exact bridge:
    # 1. Volume change at baseline variable CM/order
    eff_volume = (p_ord - b_ord) * b_var_cm_ord
    # 2. AOV / MOV change on projected orders
    eff_aov = p_ord * (p_goods_margin_ord - b_goods_margin_ord)
    # 3. Delivery fee change on projected orders
    eff_fee = p_ord * (p_fee_ord - b_fee_ord)
    # 4. Rider cost change on projected orders
    eff_rider = -p_ord * (p_rider_ord - b_rider_ord)
    # 5. Packaging cost change on projected orders
    eff_pack = -p_ord * (p_pack_ord - b_pack_ord)
    # 6. Fixed store cost change (store count + rate + hour proration)
    eff_store = -(proj["store_cost"] - base["store_cost"])

    return [
        {"driver": "Order Volume Change", "impact_inr": round(eff_volume, 2), "note": f"{int(round(p_ord - b_ord)):+,} orders at baseline var CM ₹{b_var_cm_ord:,.2f}/ord"},
        {"driver": "Basket Size / MOV Impact", "impact_inr": round(eff_aov, 2), "note": f"AOV change assumption: {params.aov_change_pct:+.1f}% (22% net margin)"},
        {"driver": "Delivery Fee Change", "impact_inr": round(eff_fee, 2), "note": f"₹{b_fee_ord:,.2f} -> ₹{p_fee_ord:,.2f} per order"},
        {"driver": "Rider Cost Change", "impact_inr": round(eff_rider, 2), "note": f"₹{b_rider_ord:,.2f} -> ₹{p_rider_ord:,.2f} per order"},
        {"driver": "Packaging Cost Change", "impact_inr": round(eff_pack, 2), "note": f"₹{b_pack_ord:,.2f} -> ₹{p_pack_ord:,.2f} per order"},
        {"driver": "Night Store Fixed Cost", "impact_inr": round(eff_store, 2), "note": f"₹{base['store_cost']:,.0f} -> ₹{proj['store_cost']:,.0f}"},
    ]


def run_scenario_calculation(params: ScenarioParams) -> dict[str, Any]:
    """Validate inputs, fetch exact DuckDB baseline, compute scenario P&L and bridge."""
    errors = validate_scenario_params(params)
    if errors:
        return {"ok": False, "errors": errors, "empty": False, "params": params, "signature": params.signature()}

    base = get_exact_scenario_baseline(params)
    now_ist = datetime.now(IST_TZ).strftime("%d %b %Y, %H:%M:%S IST")

    if base["orders"] == 0:
        return {
            "ok": True,
            "errors": [],
            "empty": True,
            "params": params,
            "baseline": base,
            "signature": params.signature(),
            "run_timestamp_ist": now_ist,
        }

    b_ord = float(base["orders"])
    vol_mult = 1.0 + params.demand_change_pct / 100.0
    aov_mult = 1.0 + params.aov_change_pct / 100.0

    proj_ord_f = b_ord * vol_mult
    proj_gross_gmv = (base["gross_gmv"] / b_ord) * proj_ord_f * aov_mult
    proj_refunds = (base["refunds"] / b_ord) * proj_ord_f * aov_mult
    proj_net_gmv = proj_gross_gmv - proj_refunds
    proj_discounts = (base["discounts"] / b_ord) * proj_ord_f * aov_mult

    eff_fee_ord = params.delivery_fee_inr if params.delivery_fee_inr is not None else base["avg_delivery_fee"]
    eff_rider_ord = params.rider_cost_inr if params.rider_cost_inr is not None else base["avg_rider_cost"]
    eff_pack_ord = params.packaging_cost_inr if params.packaging_cost_inr is not None else base["avg_packaging_cost"]

    proj_delivery_fees = proj_ord_f * eff_fee_ord
    proj_net_rev = GROSS_MARGIN_RATE * (proj_net_gmv - proj_discounts) + proj_delivery_fees
    proj_rider_cost = proj_ord_f * eff_rider_ord
    proj_pack_cost = proj_ord_f * eff_pack_ord

    if base["includes_night"]:
        eff_store_rate = params.store_cost_per_night_inr if params.store_cost_per_night_inr is not None else 2300.0
        eff_stores_open = (
            params.night_stores_per_city * len(params.cities)
            if params.night_stores_per_city is not None
            else base["night_stores_active"]
        )
        hr_mult = base["effective_hr_factor"]
        proj_store_nights = eff_stores_open * base["operating_nights"]
        proj_store_cost = proj_store_nights * eff_store_rate * hr_mult
    else:
        eff_store_rate = 0.0
        eff_stores_open = 0
        proj_store_nights = 0
        proj_store_cost = 0.0

    proj_total_costs = proj_rider_cost + proj_pack_cost + proj_store_cost
    proj_var_cm = proj_net_rev - proj_rider_cost - proj_pack_cost
    proj_cm = proj_net_rev - proj_total_costs
    proj_cm_ord = (proj_cm / proj_ord_f) if proj_ord_f > 0 else 0.0
    proj_aov = (proj_gross_gmv / proj_ord_f) if proj_ord_f > 0 else 0.0

    projected = {
        "is_hypothetical": params.is_hypothetical_mode,
        "orders": int(round(proj_ord_f)),
        "gross_gmv": round(proj_gross_gmv, 2),
        "refunds": round(proj_refunds, 2),
        "net_gmv": round(proj_net_gmv, 2),
        "discounts": round(proj_discounts, 2),
        "delivery_fees": round(proj_delivery_fees, 2),
        "net_revenue": round(proj_net_rev, 2),
        "rider_cost": round(proj_rider_cost, 2),
        "packaging_cost": round(proj_pack_cost, 2),
        "store_cost": round(proj_store_cost, 2),
        "total_operating_costs": round(proj_total_costs, 2),
        "var_cm": round(proj_var_cm, 2),
        "var_cm_per_order": round((proj_var_cm / proj_ord_f) if proj_ord_f > 0 else 0.0, 2),
        "contribution_margin": round(proj_cm, 2),
        "cm_per_order": round(proj_cm_ord, 2),
        "repeat_metric_label": base["repeat_metric_label"],
        "aov": round(proj_aov, 2),
        "on_time_pct": base["on_time_pct"],
        "refund_rate_pct": base["refund_rate_pct"],
        "repeat_rate_pct": base["repeat_rate_pct"],
        "store_nights": int(proj_store_nights),
        "stores_open": int(eff_stores_open),
        "avg_delivery_fee": round(eff_fee_ord, 2),
        "avg_rider_cost": round(eff_rider_ord, 2),
        "avg_packaging_cost": round(eff_pack_ord, 2),
        "store_cost_rate": round(eff_store_rate, 2),
    }

    bridge = _compute_driver_bridge(base, projected, params)
    # Build scaled city projection table when running hypothetical mode
    city_proj_df = base["supporting_by_city"].copy()
    if not city_proj_df.empty and params.is_hypothetical_mode:
        c_ord = city_proj_df["orders"].astype(float) * vol_mult
        c_net_gmv = city_proj_df["net_gmv"].astype(float) * vol_mult * aov_mult
        c_disc = city_proj_df["discounts"].astype(float) * vol_mult * aov_mult
        c_fees = c_ord * eff_fee_ord
        c_net_rev = GROSS_MARGIN_RATE * (c_net_gmv - c_disc) + c_fees
        c_rider = c_ord * eff_rider_ord
        c_pack = c_ord * eff_pack_ord
        if base["includes_night"]:
            c_stores = (
                params.night_stores_per_city
                if params.night_stores_per_city is not None
                else city_proj_df["night_stores"]
            )
            c_store_cost = c_stores * city_proj_df["op_nights"] * eff_store_rate * base["effective_hr_factor"]
        else:
            c_store_cost = 0.0
        c_cm = c_net_rev - c_rider - c_pack - c_store_cost
        city_proj_df["proj_orders"] = c_ord.round(0).astype(int)
        city_proj_df["proj_net_revenue"] = c_net_rev.round(2)
        city_proj_df["proj_total_costs"] = (c_rider + c_pack + c_store_cost).round(2)
        city_proj_df["proj_cm"] = c_cm.round(2)
        city_proj_df["proj_cm_per_order"] = (c_cm / c_ord.replace(0, float("nan"))).fillna(0.0).round(2)
        city_proj_df["delta_cm"] = (city_proj_df["proj_cm"] - city_proj_df["contribution_margin"]).round(2)

    return {
        "ok": True,
        "errors": [],
        "empty": False,
        "params": params,
        "baseline": base,
        "projected": projected,
        "delta_cm": round(proj_cm - base["contribution_margin"], 2),
        "delta_cm_per_order": round(proj_cm_ord - base["cm_per_order"], 2),
        "delta_orders": projected["orders"] - base["orders"],
        "delta_net_revenue": round(proj_net_rev - base["net_revenue"], 2),
        "delta_operating_costs": round(proj_total_costs - base["total_operating_costs"], 2),
        "driver_bridge": bridge,
        "city_comparison": city_proj_df,
        "sql_used": base["sql_used"],
        "signature": params.signature(),
        "run_timestamp_ist": now_ist,
    }


def generate_dynamic_result_explanation(result: dict[str, Any]) -> dict[str, Any]:
    """Generate a strictly data-grounded 8-part business explanation from calculated results."""
    p: ScenarioParams = result["params"]
    b = result["baseline"]
    pr = result["projected"]
    delta_cm = float(result["delta_cm"])
    delta_cm_ord = float(result["delta_cm_per_order"])
    bridge = result["driver_bridge"]

    active_drivers = [d for d in bridge if abs(d["impact_inr"]) >= 1.0]
    active_drivers_sorted = sorted(active_drivers, key=lambda d: d["impact_inr"], reverse=True)
    top_pos = [d for d in active_drivers_sorted if d["impact_inr"] > 0]
    top_neg = sorted([d for d in active_drivers if d["impact_inr"] < 0], key=lambda d: d["impact_inr"])

    cities_txt = ", ".join(p.cities)
    label_mode = "Hypothetical scenario" if p.is_hypothetical_mode else "Historical actual slice"
    sign_word = "positive (profitable)" if pr["contribution_margin"] >= 0 else "negative (loss-making)"

    what_it_means = (
        f"For {cities_txt} during {p.operating_hours} ({p.date_start} to {p.date_end}; "
        f"Experiment: {p.experiment_group}; Stores: {', '.join(p.stores) if p.stores else 'All'}; Customer: {p.customer_segment}), "
        f"the {label_mode.lower()} produces a {sign_word} contribution margin of "
        f"₹{pr['contribution_margin']:,.2f} across {pr['orders']:,} orders "
        f"(₹{pr['cm_per_order']:,.2f} per order; Variable CM excl. fixed store cost: ₹{pr['var_cm_per_order']:,.2f}/order)."
    )

    how_calculated = (
        f"Net Revenue = 22% × (Net GMV ₹{pr['net_gmv']:,.2f} − Discounts ₹{pr['discounts']:,.2f}) "
        f"+ Delivery Fees ₹{pr['delivery_fees']:,.2f} = ₹{pr['net_revenue']:,.2f}. "
        f"Subtract Rider Cost (₹{pr['rider_cost']:,.2f}), Packaging (₹{pr['packaging_cost']:,.2f}), "
        f"and Night Store Fixed Cost (₹{pr['store_cost']:,.2f}) = ₹{pr['contribution_margin']:,.2f}. "
        f"Dividing by {pr['orders']:,} orders yields ₹{pr['cm_per_order']:,.2f}/order."
    )

    dataset_fields_used = (
        "orders_delivered.parquet (`order_id`, `customer_id`, `store_id`, `city`, `order_date`, "
        "`order_hour`, `is_night`, `since_launch`, `gmv`, `refund_amount`, `net_gmv`, `discount`, "
        "`delivery_fee`, `net_revenue`, `rider_cost`, `packaging_cost`, `is_on_time`, `experiment_group`) "
        "and store_nights.parquet (`store_id`, `city`, `night_date`, `night_orders`, `store_night_cost` — "
        "retaining zero-order store-nights)."
    )

    if abs(delta_cm) < 1.0:
        why_changed = (
            "Projected results match the historical baseline closely because the selected levers equal "
            "the observed averages for this slice."
        )
    else:
        parts = []
        if top_pos:
            parts.append(
                "Largest tailwinds: "
                + ", ".join(f"{d['driver']} (+₹{d['impact_inr']:,.0f})" for d in top_pos[:2])
            )
        if top_neg:
            parts.append(
                "Largest headwinds: "
                + ", ".join(f"{d['driver']} (₹{d['impact_inr']:,.0f})" for d in top_neg[:2])
            )
        why_changed = ". ".join(parts) + "."

    baseline_comparison = (
        f"Compared with the actual historical baseline for this exact slice "
        f"(₹{b['contribution_margin']:,.2f} total, ₹{b['cm_per_order']:,.2f}/order across {b['orders']:,} orders), "
        f"this scenario shifts total contribution margin by {delta_cm:+,.2f} INR "
        f"({delta_cm_ord:+,.2f} INR/order) and operating costs by {result['delta_operating_costs']:+,.2f} INR."
    )

    if pr["contribution_margin"] >= 0 and b["contribution_margin"] < 0:
        business_impact = (
            f"This configuration flips {cities_txt} from a historical loss of ₹{b['contribution_margin']:,.0f} "
            f"to a surplus of ₹{pr['contribution_margin']:,.0f} — saving ₹{delta_cm:,.0f} over the selected window "
            "without eliminating core midnight availability."
        )
    elif pr["contribution_margin"] >= 0:
        business_impact = (
            f"Operations generate ₹{pr['contribution_margin']:,.0f} toward corporate overhead "
            f"(₹{pr['cm_per_order']:,.2f}/order), supporting sustainable fulfillment."
        )
    else:
        business_impact = (
            f"At ₹{pr['cm_per_order']:,.2f}/order, net revenue after discounts and refunds does not yet cover "
            f"combined rider, packaging, and store-night costs. Each additional order at these economics adds "
            f"to the ₹{abs(pr['contribution_margin']):,.0f} operating deficit unless fixed costs are trimmed or fees/AOV rise."
        )

    actions: list[str] = []
    if pr["contribution_margin"] < 0:
        if pr["avg_delivery_fee"] < 25.0:
            actions.append("Restore or test at least a ₹25 night delivery fee (free only above a higher MOV threshold).")
        if b["includes_night"] and pr["store_cost"] > 0 and pr["store_cost"] / pr["orders"] > 50.0:
            actions.append("Consolidate low-density dark stores or trim late-night hours (02:00–04:00 IST) to reduce fixed cost per order.")
        if pr["avg_rider_cost"] >= 55.0 and b["includes_night"]:
            actions.append("Review night rider shift utilization and batching to lower per-order rider payouts.")
        if b["refund_rate_pct"] > 2.2:
            actions.append(f"Audit pick-pack and cold-chain QA to reduce the {b['refund_rate_pct']:.2f}% refund rate toward daytime levels (~1.8%).")
        if pr["aov"] < 520.0:
            actions.append(f"Test basket-building bundles or a Minimum Order Value (MOV) to lift AOV from ₹{pr['aov']:,.0f} toward ₹550+.")
    else:
        actions.append("Pilot these settings in a controlled 4-week rollout while monitoring repeat rate and 15-minute SLA compliance.")
        if delta_cm > 0 and b["repeat_rate_pct"] >= 60.0:
            actions.append(f"Leverage the {b['repeat_rate_pct']:.2f}% historical repeat rate to track whether any fee or MOV change drives churn.")

    if not actions:
        actions.append("Monitor weekly contribution margin per store-night before expanding to additional stores or cities.")

    assumptions_and_limitations = (
        f"Demand volume ({p.demand_change_pct:+.1f}%) and AOV ({p.aov_change_pct:+.1f}%) changes are explicit user assumptions — "
        "changing the delivery fee does NOT automatically assume a demand response. "
        f"Historical {pr.get('repeat_metric_label', 'repeat rate')} ({b['repeat_rate_pct']:.2f}%), on-time SLA ({b['on_time_pct']:.2f}%), and refund rate "
        f"({b['refund_rate_pct']:.2f}%) are held at observed slice values as reference baselines; store consolidation may increase rider travel radii. "
        + (
            "IMPORTANT: Because this slice filters by experiment group or customer segment, 100% of dark-store fixed overhead for the selected cities/dates/stores remains attached (fixed store cost cannot be split by user cohort without an allocation rule — inspect Variable CM/order too). "
            if b.get("fixed_store_cost_is_unallocated")
            else ""
        )
        + (
            "Partial-night hour selections prorate fixed night store cost by 50% (2 of 4 open hours)."
            if params_uses_proration(p, b)
            else ""
        )
    ).strip()

    return {
        "headline": f"Contribution Margin: ₹{pr['cm_per_order']:,.2f}/order ({'Profitable' if pr['contribution_margin'] >= 0 else 'Loss-Making'})",
        "what_it_means": what_it_means,
        "how_calculated": how_calculated,
        "dataset_fields_used": dataset_fields_used,
        "why_changed": why_changed,
        "baseline_comparison": baseline_comparison,
        "business_impact": business_impact,
        "next_actions": actions,
        "assumptions_and_limitations": assumptions_and_limitations,
    }


ALL_CITIES_CANONICAL = ("Bengaluru", "Gurugram", "Hyderabad", "Mumbai")
OFFICIAL_START_DATE = "2026-09-28"
OFFICIAL_END_DATE = "2026-11-22"


def get_official_baseline_for_hours(operating_hours: str) -> dict[str, Any]:
    """Return the exact unfiltered Official Post-Launch Baseline matching the same operating window."""
    # Map 2-hr sub-windows to the full Night baseline when comparing against official benchmarks
    ref_hours = (
        "Night (00:00–04:00 IST)"
        if operating_hours in ("Night (00:00–04:00 IST)", "Early Night (00:00–01:59 IST)", "Late Night (02:00–03:59 IST)")
        else ("Day (06:00–23:59 IST)" if operating_hours == "Day (06:00–23:59 IST)" else "All Operating Hours (00:00–23:59 IST)")
    )
    off_params = ScenarioParams(
        cities=ALL_CITIES_CANONICAL,
        date_start=OFFICIAL_START_DATE,
        date_end=OFFICIAL_END_DATE,
        weeks=(),
        operating_hours=ref_hours,
        experiment_group="All",
        stores=(),
        customer_segment="All",
        is_hypothetical_mode=False,
    )
    base = get_exact_scenario_baseline(off_params)
    return {"params": off_params, "metrics": base, "ref_hours": ref_hours}


def _format_filters_summary(p: ScenarioParams) -> str:
    wk = ", ".join(f"W{w}" for w in p.weeks) if p.weeks else "W9–W16 (All post-launch weeks)"
    st_txt = ", ".join(p.stores) if p.stores else "All stores"
    return (
        f"Cities: {', '.join(p.cities)} | Dates: {p.date_start} to {p.date_end} | Weeks: {wk} | "
        f"Hours: {p.operating_hours} | Experiment: {p.experiment_group} | Stores: {st_txt} | Customer: {p.customer_segment}"
    )


def build_official_vs_filtered_diff(result: dict[str, Any], official: dict[str, Any]) -> tuple[pd.DataFrame, list[str], bool]:
    """Compare the active/selected result against the Official Unfiltered Post-Launch Baseline."""
    p: ScenarioParams = result["params"]
    op: ScenarioParams = official["params"]
    om = official["metrics"]
    pr = result["projected"]

    differs = (
        set(p.cities) != set(op.cities)
        or p.date_start != op.date_start
        or p.date_end != op.date_end
        or bool(p.weeks)
        or p.operating_hours != op.operating_hours
        or p.experiment_group != "All"
        or bool(p.stores)
        or p.customer_segment != "All"
        or p.is_hypothetical_mode
    )

    reasons: list[str] = []
    if set(p.cities) != set(op.cities):
        reasons.append(f"City filter restricted to {len(p.cities)} of 4 cities ({', '.join(p.cities)} vs all 4).")
    if p.date_start != op.date_start or p.date_end != op.date_end:
        reasons.append(f"Date range changed from {op.date_start}–{op.date_end} to {p.date_start}–{p.date_end}.")
    if p.weeks:
        reasons.append(f"Week filter restricted to {', '.join(f'W{w}' for w in p.weeks)} (vs W9–W16).")
    if p.operating_hours != op.operating_hours:
        reasons.append(f"Operating hours narrowed to {p.operating_hours} (vs official {op.operating_hours}; fixed night store cost {'prorated 50%' if params_uses_proration(p, result['baseline']) else 'kept at 100%'}).")
    if p.experiment_group != "All":
        reasons.append(f"Filtered to single experiment arm '{p.experiment_group}' (~50% of orders; note 100% of dark-store fixed cost remains attached unless allocated).")
    if p.stores:
        reasons.append(f"Filtered to {len(p.stores)} specific store(s): {', '.join(p.stores)}.")
    if p.customer_segment != "All":
        reasons.append(f"Filtered to customer behaviour '{p.customer_segment}' (100% of dark-store fixed cost remains unallocated).")
    if p.is_hypothetical_mode:
        reasons.append(f"Hypothetical simulation levers applied (Fee ₹{pr['avg_delivery_fee']:,.2f}, Rider ₹{pr['avg_rider_cost']:,.2f}, Pack ₹{pr['avg_packaging_cost']:,.2f}, Store ₹{pr['store_cost_rate']:,.0f}/night × {pr['stores_open']} stores, AOV {p.aov_change_pct:+.1f}%, Vol {p.demand_change_pct:+.1f}%).")

    rep_lbl = pr.get("repeat_metric_label", "Repeat Rate")
    sel_lbl = "Hypothetical Scenario" if p.is_hypothetical_mode else "Filtered Actuals"
    rows = [
        ("Delivered Orders", f"{om['orders']:,}", f"{pr['orders']:,}", f"{pr['orders'] - om['orders']:+,}"),
        ("Net GMV (₹)", f"₹{om['net_gmv']:,.2f}", f"₹{pr['net_gmv']:,.2f}", f"₹{pr['net_gmv'] - om['net_gmv']:+,.2f}"),
        ("Net Revenue (₹)", f"₹{om['net_revenue']:,.2f}", f"₹{pr['net_revenue']:,.2f}", f"₹{pr['net_revenue'] - om['net_revenue']:+,.2f}"),
        ("AOV — Gross GMV (₹)", f"₹{om['aov']:,.2f}", f"₹{pr['aov']:,.2f}", f"₹{pr['aov'] - om['aov']:+,.2f}"),
        ("Refund Rate (% Gross GMV)", f"{om['refund_rate_pct']:.2f}%", f"{pr['refund_rate_pct']:.2f}%", f"{pr['refund_rate_pct'] - om['refund_rate_pct']:+.2f} pp"),
        ("On-Time Delivery %", f"{om['on_time_pct']:.2f}%", f"{pr['on_time_pct']:.2f}%", f"{pr['on_time_pct'] - om['on_time_pct']:+.2f} pp"),
        (f"{rep_lbl} (%)", f"{om['repeat_rate_pct']:.2f}%", f"{pr['repeat_rate_pct']:.2f}%", f"{pr['repeat_rate_pct'] - om['repeat_rate_pct']:+.2f} pp"),
        ("Variable CM / Order (₹)", f"₹{om['var_cm_per_order']:,.2f}", f"₹{pr['var_cm_per_order']:,.2f}", f"₹{pr['var_cm_per_order'] - om['var_cm_per_order']:+,.2f}"),
        ("Contribution Margin (₹)", f"₹{om['contribution_margin']:,.2f}", f"₹{pr['contribution_margin']:,.2f}", f"₹{pr['contribution_margin'] - om['contribution_margin']:+,.2f}"),
        ("Contribution Margin / Order (₹)", f"₹{om['cm_per_order']:,.2f}", f"₹{pr['cm_per_order']:,.2f}", f"₹{pr['cm_per_order'] - om['cm_per_order']:+,.2f}"),
    ]
    df = pd.DataFrame(rows, columns=[
        "Metric",
        f"Official Baseline ({op.date_start} to {op.date_end}, W9–W16)",
        f"{sel_lbl} ({p.date_start} to {p.date_end})",
        "Difference (Selected − Official)",
    ])
    return df, reasons, differs


def build_eight_metric_explanations(result: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Build complete 8-field audit explanations for all 8 core business metrics."""
    p: ScenarioParams = result["params"]
    b = result["baseline"]
    pr = result["projected"]
    flt = _format_filters_summary(p)
    src = "orders_delivered.parquet (cleaned DELIVERED orders, UTC→IST normalized, `-R` refunds linked by parent order_id) & store_nights.parquet (calendar cross-join incl. zero-order store-nights)."
    rep_lbl = pr.get("repeat_metric_label", "Repeat Rate")
    mode_lbl = "Hypothetical projection" if p.is_hypothetical_mode else "Verified actuals"

    return {
        "Contribution Margin (Total & / Order)": {
            "actual_value": f"₹{pr['contribution_margin']:,.2f} total | ₹{pr['cm_per_order']:,.2f}/order (Variable CM/ord: ₹{pr['var_cm_per_order']:,.2f})",
            "definition": "Net profit or loss remaining after subtracting variable delivery/packaging costs and applicable fixed night store operating overhead from Net Revenue.",
            "formula": "Net Revenue − Rider Cost − Packaging Cost − Night Store Fixed Cost (all divided by Delivered Orders for CM/order).",
            "selected_filters": flt,
            "source_data": src,
            "calculation_breakdown": f"Net Rev ₹{pr['net_revenue']:,.2f} − Rider ₹{pr['rider_cost']:,.2f} − Pack ₹{pr['packaging_cost']:,.2f} − Store Fixed ₹{pr['store_cost']:,.2f} = ₹{pr['contribution_margin']:,.2f} ÷ {pr['orders']:,} orders = ₹{pr['cm_per_order']:,.2f}/ord.",
            "business_interpretation": f"{mode_lbl}: {'Operations self-fund direct costs and contribute surplus to corporate overhead.' if pr['contribution_margin'] >= 0 else 'Operations burn cash on a fully-loaded basis; fixed store cost and/or fees need rebalancing.'}",
            "management_action": "Maintain pricing and monitor weekly SLA." if pr["contribution_margin"] >= 0 else "Test restoring a ₹25+ delivery fee, consolidating low-density night stores, or lifting MOV.",
        },
        "Net GMV": {
            "actual_value": f"₹{pr['net_gmv']:,.2f}",
            "definition": "Total gross merchandise value of cleaned delivered orders minus linked customer refunds.",
            "formula": "SUM(gmv) − SUM(ABS(refund_amount)) [refund `-R` rows joined on parent order_id].",
            "selected_filters": flt,
            "source_data": "orders_delivered.parquet (`gmv`, `refund_amount`, `net_gmv`).",
            "calculation_breakdown": f"Gross GMV ₹{pr['gross_gmv']:,.2f} − Linked Refunds ₹{pr['refunds']:,.2f} = ₹{pr['net_gmv']:,.2f}.",
            "business_interpretation": "Retained top-line merchandise demand after accounting for spoilage, missing items, or quality credits.",
            "management_action": "Compare Net GMV alongside CM/order so top-line growth does not mask unit losses.",
        },
        "Net Revenue": {
            "actual_value": f"₹{pr['net_revenue']:,.2f} (₹{pr['net_revenue'] / pr['orders']:,.2f}/order)" if pr["orders"] else "₹0.00",
            "definition": "Zippto's earned revenue after applying the 22% gross goods margin, subtracting promo discounts, and adding customer delivery fees.",
            "formula": "0.22 × (Net GMV − Discounts) + Delivery Fees (per `cost_sheet.json`; discounts & refunds never double-counted).",
            "selected_filters": flt,
            "source_data": "orders_delivered.parquet (`net_gmv`, `discount`, `delivery_fee`, `net_revenue`) & cost_sheet.json.",
            "calculation_breakdown": f"0.22 × (₹{pr['net_gmv']:,.2f} − ₹{pr['discounts']:,.2f}) + ₹{pr['delivery_fees']:,.2f} = ₹{pr['net_revenue']:,.2f}.",
            "business_interpretation": "True revenue pool available to pay rider payouts, packaging, and night store fixed costs.",
            "management_action": "Increase Net Revenue per order via delivery fee restoration, reduced promo leakage, or higher-margin basket bundles.",
        },
        "Average Order Value (AOV)": {
            "actual_value": f"₹{pr['aov']:,.2f} (Gross GMV / order)",
            "definition": "Mean gross basket value per cleaned delivered order (consistent with Official Q4).",
            "formula": "SUM(gmv) ÷ COUNT(delivered orders).",
            "selected_filters": flt,
            "source_data": "orders_delivered.parquet (`gmv`).",
            "calculation_breakdown": f"Gross GMV ₹{pr['gross_gmv']:,.2f} ÷ {pr['orders']:,} orders = ₹{pr['aov']:,.2f}.",
            "business_interpretation": "Smaller baskets generate less 22% gross margin to absorb fixed ₹58 night rider payouts and store overhead.",
            "management_action": "Test MOV thresholds (e.g., ₹499+) or add-on snack/essentials bundles during midnight hours.",
        },
        "Refund Rate": {
            "actual_value": f"{pr['refund_rate_pct']:.2f}% (₹{pr['refunds']:,.2f} refunded)",
            "definition": "Percentage of gross GMV refunded via `-R` refund entries linked to parent orders (consistent with Official Q9).",
            "formula": "(SUM(refund_amount) ÷ SUM(gmv)) × 100.",
            "selected_filters": flt,
            "source_data": "orders_delivered.parquet (`refund_amount`, `gmv`) with +6h refund timestamp offset corrected.",
            "calculation_breakdown": f"(₹{pr['refunds']:,.2f} ÷ ₹{pr['gross_gmv']:,.2f}) × 100 = {pr['refund_rate_pct']:.2f}%." if pr["gross_gmv"] else "Gross GMV = ₹0.",
            "business_interpretation": "Rates above daytime (~1.81%) signal pick-pack mistakes, stockouts, or cold-chain spoilage during late shifts.",
            "management_action": "Audit night-shift QC verification and fresh-item inventory checks at top-refund stores.",
        },
        rep_lbl: {
            "actual_value": f"{pr['repeat_rate_pct']:.2f}% ({b['repeat_customers']:,} / {b['active_customers']:,} customers)",
            "definition": f"Percentage of unique customers placing >=1 order in this exact window ({p.operating_hours}) who placed 2 or more orders in the same window (note: Official Q8 specifically uses Night 00:00–04:00 IST only).",
            "formula": "(Unique customers with >=2 orders in slice ÷ Unique customers with >=1 order in slice) × 100.",
            "selected_filters": flt,
            "source_data": "orders_delivered.parquet (`customer_id`, filtered window). Held as historical reference in hypothetical mode.",
            "calculation_breakdown": f"({b['repeat_customers']:,} ÷ {b['active_customers']:,}) × 100 = {b['repeat_rate_pct']:.2f}%." if b["active_customers"] else "0 active customers.",
            "business_interpretation": "Strong repeat rates (>=60%) reflect habitual demand rather than one-off curiosity.",
            "management_action": "Protect high-repeat cohorts with reliable SLAs and targeted loyalty/MOV perks instead of blanket free delivery.",
        },
        "On-Time Delivery %": {
            "actual_value": f"{pr['on_time_pct']:.2f}%",
            "definition": "Percentage of delivered orders arriving within their promised SLA minutes (15 min night SLA vs 10 min day SLA; consistent with Official Q5).",
            "formula": "AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) × 100.",
            "selected_filters": flt,
            "source_data": "orders_delivered.parquet (`is_on_time`, `delivered_minutes`, `promised_minutes`). Held as historical reference in hypothetical mode.",
            "calculation_breakdown": f"Share of {b['orders']:,} historical orders in slice meeting SLA promise = {b['on_time_pct']:.2f}%.",
            "business_interpretation": "Measures fulfillment reliability; note Night enjoys lighter traffic and a looser 15-min SLA than Day's 10-min SLA.",
            "management_action": "Preserve >=80% night SLA if dark stores are consolidated (monitor wider rider travel radii).",
        },
        "Order Volume": {
            "actual_value": f"{pr['orders']:,} orders",
            "definition": "Total cleaned, non-test, non-duplicate DELIVERED orders in the selected scope (consistent with Official Q1 post-launch subset).",
            "formula": "COUNT(DISTINCT order_id) where is_test = FALSE, status = 'DELIVERED', excluding `-R` refund rows.",
            "selected_filters": flt,
            "source_data": "orders_delivered.parquet (316,981 total over 16 weeks; 173,726 post-launch since 28 Sep 2026).",
            "calculation_breakdown": f"Historical slice: {b['orders']:,} orders" + (f" × (1 + {p.demand_change_pct:+.1f}%) = {pr['orders']:,} projected orders." if p.is_hypothetical_mode else "."),
            "business_interpretation": "Primary denominator for unit metrics (AOV, CM/order). Always evaluate orders per store-night to judge utilization.",
            "management_action": "Focus volume growth only where incremental orders carry positive variable contribution margin.",
        },
    }


def params_uses_proration(p: ScenarioParams, b: dict[str, Any]) -> bool:
    return p.prorate_store_cost_for_partial_night and b.get("effective_hr_factor", 1.0) < 1.0 and b.get("includes_night", False)


def build_scenario_comparison_df(result: dict[str, Any]) -> pd.DataFrame:
    """Create a clean Baseline vs Scenario comparison DataFrame for UI and CSV export."""
    b = result["baseline"]
    pr = result["projected"]
    label_proj = "Hypothetical Scenario" if pr["is_hypothetical"] else "Calculated Actuals"
    rows = [
        ("Delivered Orders", f"{b['orders']:,}", f"{pr['orders']:,}", f"{result['delta_orders']:+,}"),
        ("Gross GMV (₹)", f"₹{b['gross_gmv']:,.2f}", f"₹{pr['gross_gmv']:,.2f}", f"₹{pr['gross_gmv'] - b['gross_gmv']:+,.2f}"),
        ("Refunds (₹)", f"₹{b['refunds']:,.2f}", f"₹{pr['refunds']:,.2f}", f"₹{pr['refunds'] - b['refunds']:+,.2f}"),
        ("Net GMV (₹)", f"₹{b['net_gmv']:,.2f}", f"₹{pr['net_gmv']:,.2f}", f"₹{pr['net_gmv'] - b['net_gmv']:+,.2f}"),
        ("Net Revenue (₹)", f"₹{b['net_revenue']:,.2f}", f"₹{pr['net_revenue']:,.2f}", f"₹{result['delta_net_revenue']:+,.2f}"),
        ("Rider Cost (₹)", f"₹{b['rider_cost']:,.2f}", f"₹{pr['rider_cost']:,.2f}", f"₹{pr['rider_cost'] - b['rider_cost']:+,.2f}"),
        ("Packaging Cost (₹)", f"₹{b['packaging_cost']:,.2f}", f"₹{pr['packaging_cost']:,.2f}", f"₹{pr['packaging_cost'] - b['packaging_cost']:+,.2f}"),
        ("Night Store Fixed Cost (₹)", f"₹{b['store_cost']:,.2f}", f"₹{pr['store_cost']:,.2f}", f"₹{pr['store_cost'] - b['store_cost']:+,.2f}"),
        ("Total Operating Costs (₹)", f"₹{b['total_operating_costs']:,.2f}", f"₹{pr['total_operating_costs']:,.2f}", f"₹{result['delta_operating_costs']:+,.2f}"),
        ("Contribution Margin (₹)", f"₹{b['contribution_margin']:,.2f}", f"₹{pr['contribution_margin']:,.2f}", f"₹{result['delta_cm']:+,.2f}"),
        ("Contribution Margin / Order (₹)", f"₹{b['cm_per_order']:,.2f}", f"₹{pr['cm_per_order']:,.2f}", f"₹{result['delta_cm_per_order']:+,.2f}"),
        ("On-Time Delivery % (Historical Ref)", f"{b['on_time_pct']:.2f}%", f"{pr['on_time_pct']:.2f}%", "0.00 pp"),
        ("Repeat Rate % (Historical Ref)", f"{b['repeat_rate_pct']:.2f}%", f"{pr['repeat_rate_pct']:.2f}%", "0.00 pp"),
    ]
    return pd.DataFrame(rows, columns=["Metric", "Historical Baseline", label_proj, "Delta vs Baseline"])


def build_scenario_pdf_bytes(result: dict[str, Any], explanation: dict[str, Any], title: str = "Zippto Night Owl - Scenario Analysis Report") -> bytes:
    """Export calculated scenario comparison + 8-point business explanation as a ReportLab PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm, title=title)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("SH1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=14, textColor=colors.HexColor("#0F172A"), spaceAfter=4)
    h2 = ParagraphStyle("SH2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=11, textColor=colors.HexColor("#1D4ED8"), spaceBefore=8, spaceAfter=3)
    body = ParagraphStyle("SBody", parent=styles["Normal"], fontName="Helvetica", fontSize=8.8, leading=12, textColor=colors.HexColor("#1E293B"), spaceAfter=3)

    def _c(s: str) -> str:
        s = str(s).replace("₹", "Rs. ").replace("—", "-").replace("–", "-").replace("×", "x").replace("→", "->").replace("≥", ">=").replace("≤", "<=")
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    p: ScenarioParams = result["params"]
    mode_tag = "HYPOTHETICAL SCENARIO (NOT HISTORICAL ACTUALS)" if p.is_hypothetical_mode else "HISTORICAL ACTUAL SLICE"
    story = [
        Paragraph(_c(title), h1),
        Paragraph(_c(f"Mode: {mode_tag} | Generated: {result['run_timestamp_ist']} | Run Hash: {result['signature']}"), body),
        Paragraph(_c(f"Cities: {', '.join(p.cities)} | Window: {p.operating_hours} | Dates: {p.date_start} to {p.date_end} | Exp Group: {p.experiment_group}"), body),
        Spacer(1, 3 * mm),
        Paragraph("Baseline vs Selected Scenario Comparison", h2),
    ]

    comp_df = build_scenario_comparison_df(result)
    tdata = [[_c(c) for c in comp_df.columns]] + [[_c(v) for v in row] for row in comp_df.to_numpy()]
    tbl = Table(tdata, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 3 * mm))

    story.append(Paragraph("Understand These Results - Business Explanation", h2))
    for lbl, key in [
        ("1. What it means", "what_it_means"),
        ("2. How it was calculated", "how_calculated"),
        ("3. Dataset fields used", "dataset_fields_used"),
        ("4. Why it changed", "why_changed"),
        ("5. Comparison vs baseline", "baseline_comparison"),
        ("6. Business impact", "business_impact"),
        ("8. Assumptions & limitations", "assumptions_and_limitations"),
    ]:
        story.append(Paragraph(_c(f"<b>{lbl}:</b> {explanation[key]}"), body))
    story.append(Paragraph("<b>7. Suggested next actions:</b> " + _c(" | ".join(explanation["next_actions"])), body))

    doc.build(story)
    return buf.getvalue()
