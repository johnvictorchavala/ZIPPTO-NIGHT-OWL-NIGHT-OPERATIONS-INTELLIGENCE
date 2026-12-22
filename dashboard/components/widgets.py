"""Reusable Streamlit UI widgets: header, breadcrumbs, organized global filters,
accurate filter summaries, filter diagnostics, smart empty states, and chart exports.
"""

from __future__ import annotations

import datetime
import html
import plotly.graph_objects as go
import streamlit as st

from dashboard.styles.theme import style_chart
from src.decision_engine import evaluate_entity_decision
from src.metrics import GlobalFilter, compute_filter_diagnostics, get_filter_bounds

DEFAULT_START = datetime.date(2026, 9, 28)
DEFAULT_END = datetime.date(2026, 11, 22)
HOUR_BAND_OPTIONS = [
    "All",
    "Night (00:00–04:00 IST)",
    "Day (06:00–23:59 IST)",
    "00:00–01:59 (Early Night)",
    "02:00–03:59 (Late Night)",
    "06:00–11:59 (Morning)",
    "12:00–17:59 (Afternoon)",
    "18:00–23:59 (Evening)",
]
EXP_GROUP_OPTIONS = ["All", "free_delivery", "control"]
CUST_SEG_OPTIONS = ["All", "Repeat (2+ Night Orders)", "One-Time (1 Night Order)"]


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    abs_v = abs(val)
    if decimals == 0:
        return f"{sign}₹{abs_v:,.0f}"
    return f"{sign}₹{abs_v:,.{decimals}f}"


def fmt_inr_compact(val: float) -> str:
    sign = "-" if val < 0 else ""
    abs_v = abs(val)
    if abs_v >= 1e7:
        return f"{sign}₹{abs_v / 1e7:,.2f} Cr"
    if abs_v >= 1e5:
        return f"{sign}₹{abs_v / 1e5:,.2f} L"
    return f"{sign}₹{abs_v:,.0f}"


def _format_cities_label(cities: tuple[str, ...], all_cities: list[str]) -> str:
    if not cities:
        return "None selected"
    if set(cities) == set(all_cities) and len(all_cities) == 4:
        return "All 4 cities"
    if len(cities) == 1:
        return f"1 selected ({cities[0]})"
    return f"{len(cities)} selected ({', '.join(cities)})"


def _format_hour_label(hb: str) -> str:
    if hb == "All":
        return "All hours"
    if hb == "Night (00:00–04:00 IST)":
        return "Night only (00:00–04:00 IST)"
    if hb == "Day (06:00–23:59 IST)":
        return "Day only (06:00–23:59 IST)"
    return hb


def _get_active_filters_list(gf: GlobalFilter) -> list[tuple[str, str, str]]:
    """Return list of (filter_key, display_name, display_value) for non-default filters."""
    bounds = get_filter_bounds()
    all_cities = bounds["cities"]
    active: list[tuple[str, str, str]] = []
    if set(gf.cities) != set(all_cities):
        active.append(("city", "City", _format_cities_label(gf.cities, all_cities)))
    if gf.date_start != bounds["min_date_launch"].isoformat() or gf.date_end != bounds["max_date_all"].isoformat():
        active.append(("dates", "Date Range", f"{gf.date_start} to {gf.date_end}"))
    if gf.weeks:
        active.append(("weeks", "Week", ", ".join(f"W{w}" for w in gf.weeks)))
    if gf.hour_band != "All":
        active.append(("hour_band", "Hour Band", _format_hour_label(gf.hour_band)))
    if gf.experiment_group != "All":
        active.append(("experiment_group", "Experiment Group", gf.experiment_group))
    if gf.stores:
        active.append(("stores", "Store", f"{len(gf.stores)} selected ({', '.join(gf.stores)})"))
    if gf.customer_segment != "All":
        active.append(("customer_segment", "Customer Behaviour", gf.customer_segment))
    return active


def _clear_single_filter(filter_key: str) -> None:
    """Clear only one specific global filter while preserving all others."""
    bounds = get_filter_bounds()
    if filter_key == "city":
        st.session_state["gf_cities"] = list(bounds["cities"])
    elif filter_key == "dates":
        st.session_state["gf_dates"] = (bounds["min_date_launch"], bounds["max_date_all"])
    elif filter_key == "weeks":
        st.session_state["gf_weeks"] = []
    elif filter_key == "hour_band":
        st.session_state["gf_hour_band"] = "All"
    elif filter_key == "experiment_group":
        st.session_state["gf_exp_grp"] = "All"
    elif filter_key == "stores":
        st.session_state["gf_stores"] = []
    elif filter_key == "customer_segment":
        st.session_state["gf_cust_seg"] = "All"


def _reset_all_filters() -> None:
    bounds = get_filter_bounds()
    st.session_state["gf_cities"] = list(bounds["cities"])
    st.session_state["gf_dates"] = (bounds["min_date_launch"], bounds["max_date_all"])
    st.session_state["gf_weeks"] = []
    st.session_state["gf_hour_band"] = "All"
    st.session_state["gf_exp_grp"] = "All"
    st.session_state["gf_stores"] = []
    st.session_state["gf_cust_seg"] = "All"


def _sync_stores_to_cities() -> None:
    """Drop store selections that no longer belong to the selected cities."""
    bounds = get_filter_bounds()
    stores_df = bounds["stores_df"]
    sel_cities = st.session_state.get("gf_cities", bounds["cities"])
    valid_stores = set(stores_df[stores_df["city"].isin(sel_cities)]["store_id"].tolist()) if sel_cities else set()
    cur_stores = st.session_state.get("gf_stores", [])
    st.session_state["gf_stores"] = [s for s in cur_stores if s in valid_stores]


def render_app_header(bundle: dict) -> None:
    """Render two-column Executive Bento Header with live CFO verdict strip."""
    funnel = bundle["funnel"]
    q12 = bundle["questions_12"]
    exp = bundle["experiment"]["stats"]
    night = [r for r in bundle["night_vs_day"] if r["is_night"]][0]
    day = [r for r in bundle["night_vs_day"] if not r["is_night"]][0]
    n_orders = int(night["orders"])
    verdict_obj = evaluate_entity_decision(
        name="Overall Network",
        orders=n_orders,
        cm_per_order=float(night["contribution_margin_per_order"]),
        total_cm=float(night["contribution_margin"]),
        repeat_rate_pct=float(q12["q8_night_repeat_rate_pct"]),
        ontime_pct=float(night["on_time_pct"]),
        refund_rate_pct=float(night["refund_rate_pct"]),
        aov=float(night["aov_gross"]),
        rider_cost_per_order=float(night["total_rider_cost"]) / n_orders if n_orders else None,
        store_cost_per_order=float(night["total_night_store_cost"]) / n_orders if n_orders else None,
        exp_stats=exp,
    )
    decision = verdict_obj["decision"]
    badge_map = {"Continue": "badge-continue", "Modify": "badge-modify", "Stop": "badge-stop"}
    border_map = {"Continue": "var(--z-pos)", "Modify": "var(--z-warn)", "Stop": "var(--z-neg)"}
    badge_cls = badge_map.get(decision, "badge-modify")
    border_color = border_map.get(decision, "var(--z-warn)")

    n_cm = float(night["contribution_margin_per_order"])
    d_cm = float(day["contribution_margin_per_order"])
    n_cm_cls = "txt-pos" if n_cm >= 0 else "txt-neg"
    d_cm_cls = "txt-pos" if d_cm >= 0 else "txt-neg"
    d_cm_str = f"+{fmt_inr(d_cm, 2)}" if d_cm >= 0 else fmt_inr(d_cm, 2)
    lift_val = float(exp["lift_pct"])
    lift_str = f"+{lift_val:.2f}%" if lift_val >= 0 else f"{lift_val:.2f}%"

    st.markdown(
        f"""
        <div class="bento-header">
            <div class="bento-hero">
                <div class="app-brand">ZIPPTO NIGHT OWL &bull; NIGHT OPERATIONS INTELLIGENCE</div>
                <h1 class="app-title">Are late-night grocery orders making or losing money?</h1>
                <p class="app-desc">
                    Internal BI auditing 16 weeks of delivery economics (00:00–04:00 IST launched 28 Sep 2026) across Bengaluru, Mumbai, Gurugram, and Hyderabad.
                </p>
                <div class="app-meta-row">
                    <span class="meta-tag"><strong>Period:</strong> 3 Aug – 22 Nov 2026 IST</span>
                    <span class="meta-tag"><strong>Cleaned:</strong> {funnel['delivered_clean_all_16w']:,} ({funnel['raw_rows']:,} raw)</span>
                    <span class="meta-tag"><strong>Since Launch:</strong> {funnel['delivered_since_launch']:,} ({funnel['night_delivered_since_launch']:,} night)</span>
                    <span class="meta-tag"><strong>Footprint:</strong> 4 Cities &bull; 28 Stores (16 Night)</span>
                </div>
            </div>
            <div class="bento-verdict" style="border-top-color:{border_color};">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.35rem;">
                    <span style="font-size:0.7rem;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:var(--z-text-muted);">Official CFO Verdict</span>
                    <span class="badge {badge_cls}">{html.escape(decision)}</span>
                </div>
                <div class="verdict-row"><span>Night CM / Order</span><strong class="{n_cm_cls}">{fmt_inr(n_cm, 2)}</strong></div>
                <div class="verdict-row"><span>Day CM / Order</span><strong class="{d_cm_cls}">{d_cm_str}</strong></div>
                <div class="verdict-row"><span>Night Repeat Rate</span><strong>{float(q12['q8_night_repeat_rate_pct']):.2f}%</strong></div>
                <div class="verdict-row"><span>Free-Delivery Lift (ITT)</span><strong class="txt-accent">{lift_str}</strong></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_breadcrumb_and_filters(section_name: str, page_title: str, subtitle: str, gf: GlobalFilter) -> None:
    """Render breadcrumb trail, accurate filter state summary chips, and optional filter diagnostics."""
    bounds = get_filter_bounds()
    all_cities = bounds["cities"]

    st.markdown(
        f'<div class="breadcrumb-bar">Zippto Night Owl &rsaquo; {html.escape(section_name)} &rsaquo; <strong>{html.escape(page_title)}</strong></div>',
        unsafe_allow_html=True,
    )
    st.markdown(f"#### {page_title}")
    st.markdown(f'<div class="page-sub">{html.escape(subtitle)}</div>', unsafe_allow_html=True)

    # Always reflect exact selected state — never show "All 4" when fewer cities are selected!
    city_lbl = _format_cities_label(gf.cities, all_cities)
    is_full_dates = gf.date_start == bounds["min_date_launch"].isoformat() and gf.date_end == bounds["max_date_all"].isoformat()
    date_lbl = "28 Sep – 22 Nov 2026" if is_full_dates else f"{gf.date_start} to {gf.date_end}"
    week_lbl = "All weeks (W9–W16)" if not gf.weeks else ", ".join(f"W{w}" for w in gf.weeks)
    hb_lbl = _format_hour_label(gf.hour_band)
    exp_lbl = "All groups" if gf.experiment_group == "All" else gf.experiment_group
    store_lbl = "All stores" if not gf.stores else (f"1 selected ({gf.stores[0]})" if len(gf.stores) == 1 else f"{len(gf.stores)} selected")
    cust_lbl = "All customers" if gf.customer_segment == "All" else gf.customer_segment

    chips = [
        f"<strong>Cities:</strong> {html.escape(city_lbl)}",
        f"<strong>Dates:</strong> {html.escape(date_lbl)}",
        f"<strong>Weeks:</strong> {html.escape(week_lbl)}",
        f"<strong>Hour Band:</strong> {html.escape(hb_lbl)}",
        f"<strong>Experiment:</strong> {html.escape(exp_lbl)}",
        f"<strong>Stores:</strong> {html.escape(store_lbl)}",
        f"<strong>Customer:</strong> {html.escape(cust_lbl)}",
    ]
    pills_html = "".join(f'<span class="filter-pill">{c}</span>' for c in chips)
    st.markdown(f'<div class="filter-pill-bar">{pills_html}</div>', unsafe_allow_html=True)

    if st.session_state.get("show_filter_diagnostics", False):
        with st.expander("Filter Diagnostics (Sequential Record Counts)", expanded=True):
            diag = compute_filter_diagnostics(gf)
            st.caption(f"Final matching delivered orders since launch: **{diag['final_count']:,}**")
            st.dataframe(
                diag["stages"].style.format({"Records Remaining": "{:,}", "Records Removed": "{:,}"}),
                width="stretch",
                hide_index=True,
            )


def render_smart_empty_state(gf: GlobalFilter, context_label: str = "records") -> None:
    """Display an informative empty state with active filter counts, diagnostics, and per-filter clear buttons."""
    active_list = _get_active_filters_list(gf)
    diag = compute_filter_diagnostics(gf)
    recovery = diag["leave_one_out_recovery"]

    st.markdown(
        f"""
        <div class="note-panel warn">
            <strong>No matching {html.escape(context_label)} found</strong><br>
            <strong>Active restrictive filters:</strong> {len(active_list)}<br>
            The current combination of filters eliminated all matching orders.
            {f"First step dropping to 0 records: <strong>{html.escape(diag['first_zero_stage'])}</strong>." if diag['first_zero_stage'] else ""}
            No filters have been removed automatically — clear any individual filter below or reset all filters.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if active_list:
        st.markdown("**Selected Filters & One-Click Clear:**")
        cols = st.columns(min(4, len(active_list)))
        for idx, (fkey, fname, fval) in enumerate(active_list):
            rec_cnt = recovery.get(fkey, 0)
            hint = f" (clearing gives {rec_cnt:,} orders)" if rec_cnt > 0 else ""
            with cols[idx % len(cols)]:
                st.button(
                    f"Clear {fname}: {fval}{hint}",
                    key=f"empty_clr_{fkey}_{context_label}",
                    on_click=_clear_single_filter,
                    args=(fkey,),
                    width="stretch",
                )

    st.button(
        "Reset All Filters to Default",
        type="primary",
        key=f"empty_reset_all_{context_label}",
        on_click=_reset_all_filters,
    )

    with st.expander("View Filter Diagnostics Breakdown", expanded=False):
        st.dataframe(
            diag["stages"].style.format({"Records Remaining": "{:,}", "Records Removed": "{:,}"}),
            width="stretch",
            hide_index=True,
        )


def metric_card(label: str, value: str, sub: str = "", tooltip: str = "", tone: str = "") -> None:
    """Render a compact, left-accented Bento metric card with optional tooltip and semantic tone."""
    tip_html = f'<span title="{html.escape(tooltip)}" style="cursor:help;opacity:0.75;">&#9432;</span>' if tooltip else ""
    tone_cls = f" {tone}" if tone in {"pos", "neg", "warn", "night", "day", "accent"} else ""
    st.markdown(
        f"""
        <div class="metric-card{tone_cls}">
            <div class="metric-label"><span>{label}</span>{tip_html}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def note_panel(title: str, body: str, tone: str = "accent") -> None:
    """Render a clean bordered analytical note."""
    cls = "" if tone == "accent" else tone
    st.markdown(
        f'<div class="note-panel {cls}"><strong>{title}</strong><br>{body}</div>',
        unsafe_allow_html=True,
    )


def section_heading(title: str) -> None:
    st.markdown(f'<div class="section-heading">{title}</div>', unsafe_allow_html=True)


def render_plotly_with_export(
    fig: go.Figure,
    t: dict[str, str],
    key: str,
    height: int = 350,
    description: str = "",
    pattern_note: str = "",
    city_note: str = "",
    interactive_select: bool = True,
) -> None:
    """Render responsive Plotly chart with point-click inspection and analytical annotations."""
    styled = style_chart(fig, t, height=height)
    cfg = {
        "displaylogo": False,
        "toImageButtonOptions": {"format": "png", "filename": f"zippto_{key}", "height": 700, "width": 1200, "scale": 2},
    }
    if interactive_select:
        event = st.plotly_chart(styled, width="stretch", config=cfg, key=f"plt_{key}", on_select="rerun")
        pts = getattr(getattr(event, "selection", None), "points", None) or []
        if pts:
            p0 = pts[0]
            x_val = p0.get("x", p0.get("label", ""))
            y_val = p0.get("y", p0.get("value", ""))
            curve_name = p0.get("legendgroup", p0.get("customdata", ""))
            y_fmt = f"{y_val:,.2f}" if isinstance(y_val, (int, float)) else str(y_val)
            st.info(f"Selected Chart Element — X/Label: **{x_val}** | Value: **{y_fmt}**" + (f" | Series: **{curve_name}**" if curve_name else ""))
    else:
        st.plotly_chart(styled, width="stretch", config=cfg, key=f"plt_{key}")

    if description or pattern_note or city_note:
        with st.expander(f"Chart Insights & Pattern Notes ({key})"):
            if description:
                st.markdown(f"**What this chart shows:** {description}")
            if pattern_note:
                st.markdown(f"**Trends & unusual patterns:** {pattern_note}")
            if city_note:
                st.markdown(f"**City-wise differences:** {city_note}")
            if interactive_select:
                st.caption("Tip: Click any bar, line point, or heatmap cell on the chart above to inspect its exact values.")


def render_global_filters_sidebar() -> GlobalFilter:
    """Render organized, collapsible global filters in the sidebar with intelligent defaults."""
    bounds = get_filter_bounds()
    all_cities = list(bounds["cities"])
    stores_df = bounds["stores_df"]
    min_d = bounds["min_date_launch"]
    max_d = bounds["max_date_all"]

    # Intelligent non-restrictive defaults on first load
    st.session_state.setdefault("gf_cities", all_cities)
    st.session_state.setdefault("gf_dates", (min_d, max_d))
    st.session_state.setdefault("gf_weeks", [])
    st.session_state.setdefault("gf_hour_band", "All")
    st.session_state.setdefault("gf_exp_grp", "All")
    st.session_state.setdefault("gf_stores", [])
    st.session_state.setdefault("gf_cust_seg", "All")

    st.sidebar.markdown("**Global Filters**")
    st.sidebar.button("Reset All Filters", width="stretch", key="gf_reset", on_click=_reset_all_filters)

    with st.sidebar.expander("Business Filters", expanded=True):
        sel_cities = st.multiselect(
            "City",
            options=all_cities,
            key="gf_cities",
            on_change=_sync_stores_to_cities,
            help="Select one or more of the four Zippto metro markets. Defaults to all 4 cities.",
        )
        date_rng = st.date_input(
            "Date Range",
            min_value=min_d,
            max_value=max_d,
            key="gf_dates",
            help="Post-launch analysis range (28 Sep 2026 to 22 Nov 2026 IST).",
        )
        sel_weeks = st.multiselect(
            "Week",
            options=[9, 10, 11, 12, 13, 14, 15, 16],
            format_func=lambda w: f"Week {w}",
            key="gf_weeks",
            help="Filter to specific post-launch weeks (Weeks 9–16). Leave empty for all weeks.",
        )
        sel_hour_band = st.selectbox(
            "Hour Band (IST)",
            options=HOUR_BAND_OPTIONS,
            key="gf_hour_band",
            help="Filter by Night (00:00–04:00 IST), Day (06:00–23:59 IST), or granular time bands.",
        )

    with st.sidebar.expander("Experiment Filters", expanded=False):
        sel_exp_grp = st.selectbox(
            "Experiment Group",
            options=EXP_GROUP_OPTIONS,
            key="gf_exp_grp",
            help="Compare free_delivery treatment vs control (₹25 night fee) randomized cohorts.",
        )

    with st.sidebar.expander("Operational Filters", expanded=False):
        avail_stores = stores_df[stores_df["city"].isin(sel_cities)]["store_id"].tolist() if sel_cities else []
        sel_stores = st.multiselect(
            "Store",
            options=avail_stores,
            key="gf_stores",
            help="Leave empty to include all stores in the selected cities.",
        )
        sel_cust_seg = st.selectbox(
            "Customer Behaviour",
            options=CUST_SEG_OPTIONS,
            key="gf_cust_seg",
            help="Slice orders by repeat (2+ night orders) vs one-time (1 night order) night customers.",
        )

    st.sidebar.toggle(
        "Show Filter Diagnostics",
        value=st.session_state.get("show_filter_diagnostics", False),
        key="show_filter_diagnostics",
        help="Display sequential order counts remaining after each filter stage.",
    )

    if isinstance(date_rng, tuple) and len(date_rng) == 2:
        d_start, d_end = date_rng[0].isoformat(), date_rng[1].isoformat()
    else:
        single = date_rng[0] if isinstance(date_rng, tuple) else date_rng
        d_start = d_end = single.isoformat()

    gf = GlobalFilter(
        cities=tuple(sel_cities),
        date_start=d_start,
        date_end=d_end,
        weeks=tuple(sel_weeks),
        hour_band=sel_hour_band,
        experiment_group=sel_exp_grp,
        stores=tuple(sel_stores),
        customer_segment=sel_cust_seg,
    )

    active_cnt = len(_get_active_filters_list(gf))
    if active_cnt > 0:
        st.sidebar.caption(f"{active_cnt} custom filter(s) active")
    else:
        st.sidebar.caption("Using default full post-launch scope")

    return gf
