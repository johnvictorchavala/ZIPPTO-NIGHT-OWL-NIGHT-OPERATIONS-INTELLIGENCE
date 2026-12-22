"""Page 19: Four-Week Night Demand Forecast (Statistical Estimates Only)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.widgets import metric_card, note_panel, render_plotly_with_export, section_heading
from src.forecast import generate_four_week_night_forecast
from src.metrics import GlobalFilter


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Four-Week Night Demand Forecast (Statistical Estimates)")
    st.markdown(
        '<div class="hypo-banner">ESTIMATE ONLY — Forecasted volumes and operating requirements are statistical projections from 56 post-launch nights, not historical actuals.</div>',
        unsafe_allow_html=True,
    )

    if not gf.cities:
        st.info("Select at least one city in Global Filters to generate a forecast.")
        return

    with st.spinner("Fitting seasonal-trend Ridge regression and 14-day walk-forward holdout validation..."):
        fc = generate_four_week_night_forecast(gf.cities)

    if fc.get("empty"):
        st.info("Insufficient night history for selected cities.")
        return

    net = fc["network"]
    hist = net["history"]
    fut = net["forecast"]
    m = net["metrics"]
    weekly_df = fc["weekly_summary"]
    city_df = fc["city_summary"]

    tot_fore = int(round(fut["orders"].sum()))
    tot_low = int(round(fut["lower_95"].sum()))
    tot_high = int(round(fut["upper_95"].sum()))
    last_28 = int(round(hist.tail(28)["orders"].sum()))

    c = st.columns(4)
    with c[0]:
        metric_card("4-Week Forecast (Estimate)", f"{tot_fore:,} orders", f"Prior 28 days actual: {last_28:,}")
    with c[1]:
        metric_card("95% Uncertainty Interval", f"{tot_low:,} – {tot_high:,}", "Next 28 days total night orders")
    with c[2]:
        metric_card("Holdout Validation (MAPE)", f"{m['mape_pct']:.2f}%", f"14-day holdout MAE: {m['mae']:.1f} | RMSE: {m['rmse']:.1f}")
    with c[3]:
        avg_riders = int(weekly_df["est_riders_per_night_at_8_ord_shift"].mean())
        metric_card("Est. Night Riders Needed", f"~{avg_riders} / night", "Assuming ~8 orders/rider 4h shift")

    # Historical + Forecast + Uncertainty Band Chart
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=hist["order_date"], y=hist["orders"], mode="lines+markers", name="Historical Actuals",
        line=dict(color=t["day"], width=2),
    ))
    fig.add_trace(go.Scatter(
        x=fut["order_date"], y=fut["upper_95"], mode="lines", line=dict(width=0),
        showlegend=False, hoverinfo="skip",
    ))
    fig.add_trace(go.Scatter(
        x=fut["order_date"], y=fut["lower_95"], mode="lines", line=dict(width=0),
        fill="tonexty", fillcolor="rgba(59, 130, 246, 0.14)", name="95% Uncertainty Band",
    ))
    fig.add_trace(go.Scatter(
        x=fut["order_date"], y=fut["upper_80"], mode="lines", line=dict(width=0),
        showlegend=False, hoverinfo="skip",
    ))
    fig.add_trace(go.Scatter(
        x=fut["order_date"], y=fut["lower_80"], mode="lines", line=dict(width=0),
        fill="tonexty", fillcolor="rgba(59, 130, 246, 0.25)", name="80% Uncertainty Band",
    ))
    fig.add_trace(go.Scatter(
        x=fut["order_date"], y=fut["orders"], mode="lines+markers", name="4-Week Forecast (Estimate)",
        line=dict(color=t["accent"], width=2.5, dash="dash"),
    ))
    fig.update_layout(title="Daily Night Demand: 56-Day Actuals vs 28-Day Forecast (Estimates)", yaxis_title="Night Orders / Day", xaxis_title="Date (IST)")
    render_plotly_with_export(fig, t, "forecast_daily", 370)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Weekly Forecast & Rider Capacity Requirements**")
        st.dataframe(weekly_df, width="stretch", hide_index=True)
    with col2:
        fig_c = px.bar(
            city_df, x="city", y="next_28d_forecast_orders",
            text="next_28d_forecast_orders",
            color_discrete_sequence=[t["accent"]],
            title="Estimated Next 28-Day Night Demand by City",
            labels={"city": "City", "next_28d_forecast_orders": "Estimated Orders"},
        )
        fig_c.update_traces(textposition="outside")
        render_plotly_with_export(fig_c, t, "forecast_city", 310)

    section_heading("City-Level Forecast & Store Capacity Table")
    st.dataframe(city_df, width="stretch", hide_index=True)
    st.download_button("Export 4-Week City Forecast (CSV)", city_df.to_csv(index=False).encode("utf-8"), "zippto_4week_night_forecast.csv", "text/csv")

    note_panel(
        "Model Details & Forecast Limitations",
        "<strong>Method:</strong> Ridge Regression with day-of-week seasonality + linear trend trained on the 56 post-launch night days (28 Sep – 22 Nov 2026) and evaluated out-of-sample on the final 14 days.<br>"
        "<strong>Key Limitations:</strong> Only 8 weeks of night history exist (no multi-year holiday/December seasonality). Forecasts assume current pricing and 16-store footprint remain unchanged; ending free delivery or closing stores will shift actual realized volume below baseline projections.",
        tone="warn",
    )
