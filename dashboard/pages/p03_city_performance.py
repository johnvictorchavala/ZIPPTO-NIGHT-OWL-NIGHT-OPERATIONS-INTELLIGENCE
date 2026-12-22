"""Page 3: City Performance across Bengaluru, Mumbai, Gurugram, and Hyderabad."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.results_panel import render_scenario_results_panel, scroll_to_anchor
from dashboard.components.widgets import fmt_inr, fmt_inr_compact, metric_card, note_panel, render_plotly_with_export, render_smart_empty_state, section_heading
from src.metrics import GlobalFilter, get_filtered_city_metrics
from src.scenario_engine import OPERATING_HOURS_OPTIONS, ScenarioParams, run_scenario_calculation


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("City Performance & Profitability Comparison (Since Launch)")
    city_df = get_filtered_city_metrics(gf)
    if city_df.empty:
        render_smart_empty_state(gf, "city performance records")
        return

    city_tot = (
        city_df.groupby("city", as_index=False)
        .agg({"orders": "sum", "net_gmv": "sum", "gross_gmv": "sum", "refunded_gmv": "sum", "contribution_margin": "sum"})
        .sort_values("net_gmv", ascending=False)
    )
    city_tot["rank"] = range(1, len(city_tot) + 1)

    night_c = city_df[city_df["is_night"] == True].sort_values("cm_per_order")
    day_c = city_df[city_df["is_night"] == False]

    cols = st.columns(4)
    with cols[0]:
        top_c = city_tot.iloc[0]
        metric_card("#1 City (Net GMV)", top_c["city"], fmt_inr_compact(top_c["net_gmv"]))
    with cols[1]:
        if not night_c.empty:
            worst = night_c.iloc[0]
            metric_card("Worst Night CM / Order", f"{worst['city']}: {fmt_inr(worst['cm_per_order'], 2)}", f"{int(worst['orders']):,} night orders")
        else:
            metric_card("Worst Night CM / Order", "N/A", "Night excluded in filter")
    with cols[2]:
        if not night_c.empty:
            best = night_c.iloc[-1]
            metric_card("Strongest Night CM / Order", f"{best['city']}: {fmt_inr(best['cm_per_order'], 2)}", f"{int(best['orders']):,} night orders")
        else:
            metric_card("Strongest Night CM / Order", "N/A", "Night excluded in filter")
    with cols[3]:
        metric_card("Cities in Active Slice", f"{len(city_tot)}", "4 total metro markets")

    col1, col2 = st.columns(2)
    with col1:
        fig_gmv = px.bar(
            city_tot, x="city", y="net_gmv",
            text=[f"#{r} {fmt_inr_compact(v)}" for r, v in zip(city_tot["rank"], city_tot["net_gmv"])],
            color_discrete_sequence=[t["accent"]],
            title="Net GMV Ranking by City",
            labels={"city": "City", "net_gmv": "Net GMV (₹)"},
        )
        fig_gmv.update_traces(textposition="outside")
        top2_share = (city_tot.iloc[:2]["net_gmv"].sum() * 100.0 / city_tot["net_gmv"].sum()) if city_tot["net_gmv"].sum() > 0 else 0.0
        top2_names = " & ".join(city_tot.iloc[:2]["city"].tolist())
        render_plotly_with_export(
            fig_gmv, t, "city_gmv_rank", 350,
            description="Compares total Net GMV across selected cities inside the active filter slice.",
            city_note=f"Top {min(2, len(city_tot))} city/cities ({top2_names}) account for {top2_share:.1f}% of Net GMV in the active slice.",
        )

    with col2:
        fig_cm = px.bar(
            city_df, x="city", y="cm_per_order", color="segment", barmode="group",
            text=[fmt_inr(v, 2) for v in city_df["cm_per_order"]],
            color_discrete_map={"Night": t["night"], "Day": t["day"]},
            title="Night vs Day Contribution Margin per Order (Active Slice)",
            labels={"city": "City", "cm_per_order": "CM / Order (₹)", "segment": "Window"},
        )
        fig_cm.add_hline(y=0, line_dash="dot", line_color=t["negative"])
        fig_cm.update_traces(textposition="outside")
        day_range_txt = (
            f"Day ranges {fmt_inr(day_c['cm_per_order'].min(), 2)} to {fmt_inr(day_c['cm_per_order'].max(), 2)}/order"
            if not day_c.empty
            else "Day excluded by current Hour Band filter"
        )
        night_city_txt = (
            f"Worst night city in slice: {night_c.iloc[0]['city']} ({fmt_inr(night_c.iloc[0]['cm_per_order'], 2)}/ord) vs strongest: {night_c.iloc[-1]['city']} ({fmt_inr(night_c.iloc[-1]['cm_per_order'], 2)}/ord)."
            if not night_c.empty
            else "Night excluded by current Hour Band filter."
        )
        render_plotly_with_export(
            fig_cm, t, "city_cm_cmp", 350,
            description="Compares unit Contribution Margin (₹/order) across Day and Night for each selected city.",
            pattern_note=day_range_txt,
            city_note=night_city_txt,
        )

    section_heading("Detailed City Performance Table")
    table_df = city_df[[
        "city", "segment", "orders", "net_gmv", "aov", "on_time_pct", "refund_rate_pct",
        "night_store_cost", "contribution_margin", "cm_per_order"
    ]].copy()
    table_df.columns = [
        "City", "Segment", "Orders", "Net GMV (₹)", "AOV (₹)", "On-Time %",
        "Refund %", "Night Store Cost (₹)", "Contribution Margin (₹)", "CM / Order (₹)"
    ]
    st.dataframe(
        table_df.style.format({
            "Orders": "{:,}",
            "Net GMV (₹)": "₹{:,.2f}",
            "AOV (₹)": "₹{:,.2f}",
            "On-Time %": "{:.2f}%",
            "Refund %": "{:.2f}%",
            "Night Store Cost (₹)": "₹{:,.0f}",
            "Contribution Margin (₹)": "₹{:,.2f}",
            "CM / Order (₹)": "₹{:,.2f}",
        }),
        width="stretch",
        hide_index=True,
    )
    st.download_button("Export City Table (CSV)", table_df.to_csv(index=False).encode("utf-8"), "zippto_city_performance.csv", "text/csv")

    if not night_c.empty:
        worst = night_c.iloc[0]
        w_sn = int(worst["store_nights"]) if "store_nights" in worst else 0
        w_sc = float(worst["night_store_cost"])
        w_ord = int(worst["orders"])
        w_sc_ord = (w_sc / w_ord) if w_ord else 0.0
        w_util = (w_ord / w_sn) if w_sn else 0.0
        note_panel(
            f"Density Bottleneck (Active Slice): {worst['city']} Worst Night Margin ({fmt_inr(worst['cm_per_order'], 2)}/order)",
            f"In the active slice, <strong>{worst['city']}</strong> incurs <strong>{fmt_inr(w_sc, 0)}</strong> in night store fixed cost across <strong>{w_sn:,}</strong> store-nights and <strong>{w_ord:,}</strong> orders "
            f"(<strong>{w_util:.1f} orders/store-night</strong>, or <strong>{fmt_inr(w_sc_ord, 2)}/order</strong> in fixed store overhead alone).",
            tone="neg" if worst["cm_per_order"] < 0 else "pos",
        )

    section_heading("Inspect Selected City Economics (Show Results)")
    cc1, cc2, cc3 = st.columns([2, 1.5, 1.2])
    with cc1:
        cp_cities = st.multiselect("Select City or Cities (Custom Override)", options=["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"], default=list(gf.cities) or ["Hyderabad"], key="cp_sel_cities")
    with cc2:
        cp_hrs = st.selectbox("Operating Hours (Custom Override)", options=OPERATING_HOURS_OPTIONS, key="cp_sel_hrs")
    with cc3:
        st.markdown("<div style='height:1.75rem;'></div>", unsafe_allow_html=True)
        cp_show = st.button("Show Results", type="primary", width="stretch", key="cp_show_results")

    cp_overrides = []
    hb_to_op = {
        "All": "All Operating Hours (00:00–23:59 IST)",
        "Night (00:00–04:00 IST)": "Night (00:00–04:00 IST)",
        "00:00–01:59 (Early Night)": "Early Night (00:00–01:59 IST)",
        "02:00–03:59 (Late Night)": "Late Night (02:00–03:59 IST)",
        "Day (06:00–23:59 IST)": "Day (06:00–23:59 IST)",
    }
    if set(cp_cities) != set(gf.cities):
        cp_overrides.append(f"Custom Cities = <strong>{', '.join(cp_cities) or 'None'}</strong> (global sidebar = {', '.join(gf.cities) or 'None'})")
    if cp_hrs != hb_to_op.get(gf.hour_band, gf.hour_band):
        cp_overrides.append(f"Custom Hours = <strong>{cp_hrs}</strong> (global sidebar = {gf.hour_band})")
    if cp_overrides:
        note_panel(
            "Custom City Drill-Down Differs from Global Sidebar",
            "Inherited from sidebar: Date Range, Weeks, Experiment Group, Stores, Customer Behaviour. Overrides: " + " | ".join(cp_overrides) + ".",
            tone="warn",
        )

    cp_params = ScenarioParams(
        cities=tuple(cp_cities),
        date_start=gf.date_start or "2026-09-28",
        date_end=gf.date_end or "2026-11-22",
        weeks=gf.weeks,
        operating_hours=cp_hrs,
        experiment_group=gf.experiment_group,
        stores=gf.stores,
        customer_segment=gf.customer_segment,
        is_hypothetical_mode=False,
    )
    if cp_show:
        with st.spinner("Calculating city-level unit economics from DuckDB..."):
            cp_res = run_scenario_calculation(cp_params)
        if not cp_res["ok"]:
            for e in cp_res["errors"]:
                st.error(e)
            st.session_state.pop("cp_result", None)
        else:
            st.session_state["cp_run_no"] = st.session_state.get("cp_run_no", 0) + 1
            cp_res["run_number"] = st.session_state["cp_run_no"]
            st.session_state["cp_result"] = cp_res
            st.session_state["cp_explain_open"] = False
            st.session_state["cp_scroll"] = True

    if "cp_result" in st.session_state:
        if st.session_state.pop("cp_scroll", False):
            scroll_to_anchor("results_anchor_cp")
        render_scenario_results_panel(st.session_state["cp_result"], cp_params.signature(), "cp", t)
