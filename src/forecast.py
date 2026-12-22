"""Four-Week Night Demand Forecasting Engine (Estimates Only).

Uses Ridge regression with day-of-week seasonality and linear time trend over the
56-day post-launch night series, validated via 14-day walk-forward holdout.
"""

from __future__ import annotations

import math
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from src.data_loader import query_parquet


def _build_design_matrix(dates: pd.Series, origin: pd.Timestamp) -> np.ndarray:
    """Create [day_index, dow_0..dow_6] features for daily demand modeling."""
    d = pd.to_datetime(dates)
    t_idx = ((d - origin).dt.days).to_numpy(dtype=float) / 56.0
    dow = d.dt.dayofweek.to_numpy()
    ohe = np.zeros((len(d), 7), dtype=float)
    ohe[np.arange(len(d)), dow] = 1.0
    return np.column_stack([t_idx, ohe])


def _fit_and_forecast_series(daily_df: pd.DataFrame, horizon_days: int = 28) -> dict:
    """Fit Ridge seasonal-trend model on a daily order series and evaluate 14-day holdout."""
    df = daily_df.sort_values("order_date").reset_index(drop=True)
    df["order_date"] = pd.to_datetime(df["order_date"])
    origin = df["order_date"].min()

    X_all = _build_design_matrix(df["order_date"], origin)
    y_all = df["orders"].to_numpy(dtype=float)

    # Walk-forward validation: train on first 42 days (Weeks 9-14), validate on last 14 days (Weeks 15-16)
    split = max(14, len(df) - 14)
    val_model = Ridge(alpha=1.0, random_state=42)
    val_model.fit(X_all[:split], y_all[:split])
    val_pred = np.maximum(0.0, val_model.predict(X_all[split:]))
    y_val = y_all[split:]

    mae = float(np.mean(np.abs(y_val - val_pred)))
    rmse = float(math.sqrt(np.mean((y_val - val_pred) ** 2)))
    mape = float(np.mean(np.abs(y_val - val_pred) / np.maximum(1.0, y_val)) * 100.0)

    # Fit on full 56-day series for forward 28-day estimate
    full_model = Ridge(alpha=1.0, random_state=42)
    full_model.fit(X_all, y_all)
    fitted = np.maximum(0.0, full_model.predict(X_all))
    resid_std = float(np.std(y_all - fitted, ddof=1)) if len(y_all) > 8 else float(rmse)
    se_scale = max(resid_std, rmse)

    last_date = df["order_date"].max()
    future_dates = pd.date_range(last_date + pd.Timedelta(days=1), periods=horizon_days, freq="D")
    X_fut = _build_design_matrix(pd.Series(future_dates), origin)
    fut_pred = np.maximum(0.0, full_model.predict(X_fut))

    # Prediction interval expands gently with horizon uncertainty
    step_mult = np.sqrt(1.0 + (np.arange(1, horizon_days + 1) / 56.0))
    ci_80 = 1.2816 * se_scale * step_mult
    ci_95 = 1.9600 * se_scale * step_mult

    hist_out = df[["order_date", "orders"]].copy()
    hist_out["fitted"] = np.round(fitted, 1)
    hist_out["is_forecast"] = False

    fut_out = pd.DataFrame({
        "order_date": future_dates,
        "orders": np.round(fut_pred, 1),
        "lower_80": np.round(np.maximum(0.0, fut_pred - ci_80), 1),
        "upper_80": np.round(fut_pred + ci_80, 1),
        "lower_95": np.round(np.maximum(0.0, fut_pred - ci_95), 1),
        "upper_95": np.round(fut_pred + ci_95, 1),
        "is_forecast": True,
    })

    return {
        "history": hist_out,
        "forecast": fut_out,
        "metrics": {"mae": round(mae, 2), "rmse": round(rmse, 2), "mape_pct": round(mape, 2), "holdout_days": len(y_val)},
    }


def generate_four_week_night_forecast(cities: tuple[str, ...] = ("Bengaluru", "Gurugram", "Hyderabad", "Mumbai")) -> dict:
    """Forecast 4 weeks (28 days) of Night order volume at network & city levels."""
    city_filter = ", ".join("'" + c.replace("'", "''") + "'" for c in cities) if cities else "'NONE'"
    daily_city = query_parquet(f"""
        SELECT
            order_date,
            city,
            COUNT(*) AS orders
        FROM orders
        WHERE since_launch = TRUE AND is_night = TRUE AND city IN ({city_filter})
        GROUP BY 1, 2
        ORDER BY 1, 2
    """)

    if daily_city.empty:
        return {"empty": True}

    network_daily = daily_city.groupby("order_date", as_index=False)["orders"].sum()
    network_res = _fit_and_forecast_series(network_daily, horizon_days=28)

    city_forecasts: list[dict] = []
    city_daily_frames: list[pd.DataFrame] = []
    for city_name, grp in daily_city.groupby("city"):
        res = _fit_and_forecast_series(grp[["order_date", "orders"]], horizon_days=28)
        f_df = res["forecast"].copy()
        f_df["city"] = city_name
        city_daily_frames.append(f_df)

        hist_28 = float(grp.sort_values("order_date").tail(28)["orders"].sum())
        fore_28 = float(f_df["orders"].sum())
        fore_avg_night = float(f_df["orders"].mean())
        city_forecasts.append({
            "city": city_name,
            "last_28d_actual_orders": int(hist_28),
            "next_28d_forecast_orders": int(round(fore_28)),
            "forecast_lower_95": int(round(f_df["lower_95"].sum())),
            "forecast_upper_95": int(round(f_df["upper_95"].sum())),
            "avg_orders_per_night": round(fore_avg_night, 1),
            "orders_per_store_night_4stores": round(fore_avg_night / 4.0, 1),
            "orders_per_store_night_2stores": round(fore_avg_night / 2.0, 1),
            "holdout_mape_pct": res["metrics"]["mape_pct"],
            "holdout_mae": res["metrics"]["mae"],
        })

    fut_net = network_res["forecast"].copy()
    fut_net["forecast_week"] = ["Forecast Wk +1" if i < 7 else "Forecast Wk +2" if i < 14 else "Forecast Wk +3" if i < 21 else "Forecast Wk +4" for i in range(len(fut_net))]
    weekly_summary = fut_net.groupby("forecast_week", as_index=False).agg(
        forecast_orders=("orders", "sum"),
        lower_95=("lower_95", "sum"),
        upper_95=("upper_95", "sum"),
        avg_daily_orders=("orders", "mean"),
    )
    weekly_summary["forecast_orders"] = weekly_summary["forecast_orders"].round(0).astype(int)
    weekly_summary["lower_95"] = weekly_summary["lower_95"].round(0).astype(int)
    weekly_summary["upper_95"] = weekly_summary["upper_95"].round(0).astype(int)
    weekly_summary["avg_daily_orders"] = weekly_summary["avg_daily_orders"].round(1)
    # Assume a rider handles ~2.0 night trips/hour * 4 hours = ~8 orders/shift for operational capacity planning
    weekly_summary["est_riders_per_night_at_8_ord_shift"] = np.ceil(weekly_summary["avg_daily_orders"] / 8.0).astype(int)

    return {
        "empty": False,
        "network": network_res,
        "weekly_summary": weekly_summary,
        "city_summary": pd.DataFrame(city_forecasts).sort_values("next_28d_forecast_orders", ascending=False),
        "city_daily_forecast": pd.concat(city_daily_frames, ignore_index=True),
    }
