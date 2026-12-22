"""Page 8: Store-Level Night Performance & Interactive City × Hour Operations Heatmap."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.widgets import fmt_inr, fmt_inr_compact, metric_card, note_panel, render_plotly_with_export, render_smart_empty_state, section_heading
from src.metrics import GlobalFilter, get_night_city_hour_matrix, get_store_level_performance


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Night Operations Heatmap: Four Cities × Operating Hours (00:00–04:00 IST)")
    hm_df = get_night_city_hour_matrix(gf)
    store_df = get_store_level_performance(gf)

    if hm_df.empty and store_df.empty:
        render_smart_empty_state(gf, "night store operations records")
        return

    if not hm_df.empty:
        metric_choice = st.selectbox(
            "Heatmap Metric",
            options=[
                "Contribution Margin (₹)",
                "CM per Order (₹)",
                "Order Volume",
                "Net Revenue (₹)",
                "Rider Cost (₹)",
            ],
            index=0,
            key="hm_metric",
        )
        col_map = {
            "Contribution Margin (₹)": ("contribution_margin", "₹{:,.0f}", "RdYlGn"),
            "CM per Order (₹)": ("cm_per_order", "₹{:,.2f}", "RdYlGn"),
            "Order Volume": ("orders", "{:,.0f}", "Blues"),
            "Net Revenue (₹)": ("net_revenue", "₹{:,.0f}", "Blues"),
            "Rider Cost (₹)": ("rider_cost", "₹{:,.0f}", "Reds"),
        }
        val_col, fmt_str, colorscale = col_map[metric_choice]
        piv = hm_df.pivot(index="city", columns="order_hour", values=val_col).fillna(0.0)
        piv.columns = [f"{int(h):02d}:00–{int(h)+1:02d}:00 IST" for h in piv.columns]
        text_mat = [[fmt_str.format(v) for v in row] for row in piv.to_numpy()]

        fig_hm = go.Figure(
            data=go.Heatmap(
                z=piv.to_numpy(),
                x=list(piv.columns),
                y=list(piv.index),
                text=text_mat,
                texttemplate="%{text}",
                colorscale=colorscale,
                zmid=0 if "Margin" in metric_choice or "CM" in metric_choice else None,
                hovertemplate="City: %{y}<br>Hour: %{x}<br>Value: %{text}<extra></extra>",
            )
        )
        fig_hm.update_layout(title=f"City × Night Hour Heatmap — {metric_choice}")
        render_plotly_with_export(
            fig_hm, t, "night_ops_heatmap", 340,
            description=f"Matrix of {metric_choice} across all 4 cities and 4 midnight operating hours (00:00–04:00 IST).",
            pattern_note="Order volume peaks at 00:00–00:59 IST (41.9% of night orders) and falls steeply by 03:00–03:59 IST (10.1%), turning late-night hours deeply negative once fixed shift overhead is allocated.",
            city_note="Bengaluru and Mumbai post positive margin in 00:00–01:59 IST, whereas Hyderabad and Gurugram lose money across every single midnight hour.",
        )

        note_panel(
            "Operating-Hour Profitability Diagnostic",
            "Night store shift overhead is allocated equally across the 4 open hours (25% per hour) to expose marginal hour economics. "
            "Hours <strong>00:00–02:00 IST</strong> capture ~72% of night orders and generate positive CM in Bengaluru & Mumbai, whereas <strong>02:00–04:00 IST</strong> runs deep losses across all 4 cities.",
            tone="accent",
        )

    section_heading("Store-Level Night Performance (16 Night-Enabled Stores)")
    if store_df.empty:
        st.info("No store-level night rows match the active filter.")
        return

    underutilized = store_df[store_df["avg_orders_per_night"] < 30]
    c = st.columns(4)
    with c[0]:
        metric_card("Night-Enabled Stores", f"{len(store_df)}", "Across selected cities")
    with c[1]:
        metric_card("Operating Store-Nights", f"{int(store_df['total_store_nights'].sum()):,}", f"Zero-order nights: {int(store_df['zero_order_store_nights'].sum())}")
    with c[2]:
        metric_card("Night Operating Cost", fmt_inr_compact(store_df["store_operating_cost"].sum()), "₹2,300 / store-night")
    with c[3]:
        metric_card("Underutilized Stores (<30/night)", f"{len(underutilized)} / {len(store_df)}", "Prime candidates for consolidation")

    fig = px.bar(
        store_df, x="store_id", y="night_cm", color="city",
        text=[fmt_inr_compact(v) for v in store_df["night_cm"]],
        title="Night Contribution Margin by Dark Store",
        labels={"store_id": "Store", "night_cm": "Night Contribution Margin (₹)", "city": "City"},
    )
    fig.add_hline(y=0, line_dash="dot", line_color=t["negative"])
    fig.update_traces(textposition="outside")
    render_plotly_with_export(fig, t, "store_cm", 340)

    disp = store_df.copy()
    disp.columns = [
        "Store Name", "City", "Operating Nights", "Zero-Order Nights", "Orders", "Orders / Night",
        "Net GMV (₹)", "AOV (₹)", "On-Time %", "Rider Cost (₹)", "Packaging (₹)", "Night Operating Cost (₹)", "Contribution Margin (₹)", "CM / Order (₹)"
    ]
    st.dataframe(
        disp.style.format({
            "Operating Nights": "{:,}", "Zero-Order Nights": "{:,}", "Orders": "{:,}",
            "Orders / Night": "{:.2f}", "Net GMV (₹)": "₹{:,.2f}", "AOV (₹)": "₹{:,.2f}",
            "On-Time %": "{:.2f}%", "Rider Cost (₹)": "₹{:,.0f}", "Packaging (₹)": "₹{:,.0f}",
            "Night Operating Cost (₹)": "₹{:,.0f}", "Contribution Margin (₹)": "₹{:,.2f}", "CM / Order (₹)": "₹{:,.2f}",
        }),
        width="stretch",
        hide_index=True,
    )
    st.download_button("Export Store Performance (CSV)", disp.to_csv(index=False).encode("utf-8"), "zippto_store_performance.csv", "text/csv")
