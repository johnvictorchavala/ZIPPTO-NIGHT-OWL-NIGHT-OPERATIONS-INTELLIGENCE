"""Page 14: CFO Decision Centre — Dynamic Continue / Modify / Stop Engine."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.widgets import fmt_inr, metric_card, note_panel, section_heading
from src.decision_engine import DecisionThresholds, evaluate_full_decision_centre
from src.metrics import (
    GlobalFilter,
    get_filtered_city_metrics,
    get_filtered_city_retention,
    get_filtered_night_day_metrics,
)


def _badge_html(decision: str) -> str:
    cls = {"Continue": "badge-continue", "Modify": "badge-modify", "Stop": "badge-stop"}.get(decision, "badge-modify")
    return f'<span class="badge {cls}">{decision}</span>'


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("CFO Decision Centre — Dynamic Evidence-Based Recommendation")

    nd_df = get_filtered_night_day_metrics(gf)
    city_df = get_filtered_city_metrics(gf)
    city_ret_df = get_filtered_city_retention(gf)

    night_rows = nd_df[nd_df["is_night"] == True]
    night_summary = night_rows.iloc[0].to_dict() if not night_rows.empty else None
    city_night_df = city_df[city_df["is_night"] == True]

    # Compute overall repeat rate for the active slice
    if not city_ret_df.empty and city_ret_df["night_customers"].sum() > 0:
        overall_repeat_pct = float(city_ret_df["repeat_customers"].sum() * 100.0 / city_ret_df["night_customers"].sum())
    else:
        overall_repeat_pct = None

    with st.expander("Decision Scoring Weights & Configurable Thresholds", expanded=True):
        st.caption(
            "Weights: Contribution Margin (40%), Customer Retention (20%), Delivery Performance (15%), Refund Performance (10%), "
            "Experiment Evidence (15% — uses Official Full RCT across all 42,000 assigned users, unaffected by sidebar filters). "
            "Adjust thresholds and click Show Results to re-evaluate."
        )
        tc1, tc2, tc3, tc4 = st.columns([1.2, 1.2, 1.2, 1])
        with tc1:
            cm_severe = st.number_input("Severe Loss Threshold (₹/order)", value=-50.0, step=5.0, key="dec_cm_sev")
        with tc2:
            cm_target = st.number_input("Target Profitable Threshold (₹/order)", value=20.0, step=5.0, key="dec_cm_tgt")
        with tc3:
            rep_strong = st.number_input("Strong Repeat Rate Target (%)", value=60.0, step=5.0, key="dec_rep_tgt")
        with tc4:
            st.markdown("<div style='height:1.75rem;'></div>", unsafe_allow_html=True)
            dec_show = st.button("Show Results", type="primary", width="stretch", key="dec_show_results")

    dec_sig = f"{cm_severe}|{cm_target}|{rep_strong}|{gf}"
    if dec_show or "dec_applied_thresholds" not in st.session_state:
        st.session_state["dec_applied_thresholds"] = (cm_severe, cm_target, rep_strong)
        st.session_state["dec_applied_sig"] = dec_sig
        st.session_state["dec_explain_open"] = False

    if st.session_state.get("dec_applied_sig") != dec_sig:
        note_panel(
            "Thresholds or Filters Changed — Click 'Show Results' to Re-Evaluate",
            "The decision matrix below reflects your previous threshold run. Click <strong>Show Results</strong> above to update recommendations with the latest thresholds.",
            tone="warn",
        )

    ap_sev, ap_tgt, ap_rep = st.session_state["dec_applied_thresholds"]
    thresholds = DecisionThresholds(cm_target_inr=ap_tgt, cm_severe_loss_inr=ap_sev, repeat_strong_pct=ap_rep)

    res = evaluate_full_decision_centre(
        night_summary=night_summary,
        city_night_df=city_night_df,
        city_ret_df=city_ret_df,
        overall_repeat_pct=overall_repeat_pct,
        exp_stats=bundle["experiment"]["stats"],
        thresholds=thresholds,
    )
    ov = res["overall"]

    if gf.experiment_group != "All" or gf.customer_segment != "All":
        note_panel(
            "Fixed Night Store Cost Scope Notice",
            f"Active filter restricts orders to <strong>Experiment = {gf.experiment_group}</strong> / <strong>Customer = {gf.customer_segment}</strong>, while 100% of fixed night store costs remain charged. "
            "Do not use a partial-cohort CM/order figure alone to pause cities.",
            tone="warn",
        )

    # Overall recommendation banner
    c_top = st.columns([1.4, 1, 1, 1])
    with c_top[0]:
        metric_card("Overall Network Recommendation", ov["decision"].upper(), f"Composite Score: {ov['composite_score']:.1f}/100 | Confidence: {ov['confidence']}")
    with c_top[1]:
        cm_txt = fmt_inr(ov["cm_per_order"], 2) if ov["cm_per_order"] is not None else "N/A"
        metric_card("Night CM / Order", cm_txt, f"Total: {fmt_inr(ov['total_cm'], 0) if ov['total_cm'] is not None else 'N/A'}")
    with c_top[2]:
        rep_txt = f"{ov['repeat_rate_pct']:.2f}%" if ov["repeat_rate_pct"] is not None else "N/A"
        metric_card("Night Repeat Rate", rep_txt, f"{ov['orders']:,} night orders in slice")
    with c_top[3]:
        ot_txt = f"{ov['ontime_pct']:.2f}%" if ov["ontime_pct"] is not None else "N/A"
        rr_txt = f"{ov['refund_rate_pct']:.2f}%" if ov["refund_rate_pct"] is not None else "N/A"
        metric_card("On-Time % | Refund %", f"{ot_txt} | {rr_txt}", "Operational health indicators")

    # Three scenario evaluation cards (Continue / Modify / Stop)
    section_heading("Three Strategic Scenario Evaluations")
    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        active = " [SELECTED]" if ov["decision"] == "Continue" else ""
        note_panel(
            f"Scenario A: CONTINUE{active}",
            f"{_badge_html('Continue')} Maintain current 00:00–04:00 operations unchanged.<br><br>"
            "<strong>Eligibility:</strong> Requires positive night CM/order (>= ₹0) and composite score >= 65.<br>"
            f"<strong>Current Evidence:</strong> Night CM/order is {fmt_inr(ov['cm_per_order'], 2) if ov['cm_per_order'] is not None else 'N/A'} — failing the financial viability guardrail.",
            tone="pos" if ov["decision"] == "Continue" else "accent",
        )
    with sc2:
        active = " [SELECTED]" if ov["decision"] == "Modify" else ""
        note_panel(
            f"Scenario B: MODIFY{active}",
            f"{_badge_html('Modify')} Restructure pricing, store footprint, and shift quality.<br><br>"
            "<strong>Eligibility:</strong> Negative or fragile margin alongside strong organic repeat retention or mixed city profitability.<br>"
            f"<strong>Current Evidence:</strong> {ov['reason']}",
            tone="warn" if ov["decision"] == "Modify" else "accent",
        )
    with sc3:
        active = " [SELECTED]" if ov["decision"] == "Stop" else ""
        note_panel(
            f"Scenario C: STOP{active}",
            f"{_badge_html('Stop')} Discontinue midnight-to-4 AM delivery in unsustainable segments.<br><br>"
            f"<strong>Eligibility:</strong> Severe losses (<= ₹{ap_sev:,.0f}/order) paired with weak retention/operations or low composite score.<br>"
            f"<strong>Network Context [Official Baseline]:</strong> While network-wide shutdown risks forfeiting an {bundle['questions_12']['q8_night_repeat_rate_pct']:.2f}% night repeat habit, individual low-density cities should be evaluated independently in the matrix below.",
            tone="neg" if ov["decision"] == "Stop" else "accent",
        )

    # City-level independent decision table
    section_heading("City-Level Independent Decision Matrix")
    if res["cities"]:
        city_table = pd.DataFrame([
            {
                "City": c["entity"],
                "Night Orders": c["orders"],
                "Night CM / Order (₹)": c["cm_per_order"],
                "Repeat Rate %": c["repeat_rate_pct"],
                "On-Time %": c["ontime_pct"],
                "Refund %": c["refund_rate_pct"],
                "Score (/100)": c["composite_score"],
                "Decision": c["decision"],
                "Reason": c["reason"],
                "Recommended Next Action": c["next_action"],
            }
            for c in res["cities"]
        ])
        st.dataframe(
            city_table.style.format({
                "Night Orders": "{:,}",
                "Night CM / Order (₹)": "₹{:,.2f}",
                "Repeat Rate %": "{:.2f}%",
                "On-Time %": "{:.2f}%",
                "Refund %": "{:.2f}%",
                "Score (/100)": "{:.1f}",
            }),
            width="stretch",
            hide_index=True,
        )
        st.download_button("Export City Decisions (CSV)", city_table.to_csv(index=False).encode("utf-8"), "zippto_city_decisions.csv", "text/csv")

    # Structured evidence & explainability
    section_heading("Executive Decision Deep Dive: Modify & Stop Evidence Breakdown")
    for c in res["cities"]:
        if c["decision"] in ("Modify", "Stop"):
            with st.expander(f"{c['entity']} — {c['decision']} Recommendation Details (CM/Order: {fmt_inr(c['cm_per_order'], 2)})", expanded=(c["entity"] in ("Hyderabad", "Bengaluru"))):
                st.markdown(f"**1. Evidence Supporting `{c['decision']}`:** {c['reason']}")
                st.markdown(
                    f"**2. Relevant KPIs:** Night Orders = `{c['orders']:,}` | Night CM/Order = `{fmt_inr(c['cm_per_order'], 2)}` | "
                    f"Repeat Rate = `{c['repeat_rate_pct']:.2f}%` | On-Time SLA = `{c['ontime_pct']:.2f}%` | Refund Rate = `{c['refund_rate_pct']:.2f}%` | Composite Score = `{c['composite_score']:.1f}/100`."
                )
                st.markdown(f"**3. Financial Implications:** Current 8-week night contribution margin is `{fmt_inr(c['total_cm'], 0)}` across `{c['orders']:,}` orders.")
                st.markdown(
                    "**4. Risks & Assumptions:** Consolidating dark stores assumes riders cover slightly wider midnight delivery radii within the 15-minute SLA; "
                    "ending fee waivers assumes repeat buyers tolerate a ₹25 delivery fee with at most modest (~13–15%) frequency churn."
                )
                st.markdown("**5. Changes That Could Improve Performance:**")
                for act in c.get("all_actions", [c["next_action"]]):
                    st.markdown(f"- {act}")

    section_heading("Understand These Results")
    if st.button("Hide Explanation" if st.session_state.get("dec_explain_open", False) else "Explain Results", key="dec_explain_btn"):
        st.session_state["dec_explain_open"] = not st.session_state.get("dec_explain_open", False)
        st.rerun()

    if st.session_state.get("dec_explain_open", False):
        note_panel(
            f"Decision Rationale: {ov['decision'].upper()} (Score {ov['composite_score']:.1f}/100 | Confidence: {ov['confidence']})",
            f"<strong>What this result means:</strong> Under thresholds Severe Loss = ₹{ap_sev:,.0f}/order, Profit Target = ₹{ap_tgt:,.0f}/order, and Strong Repeat = {ap_rep:.0f}%, the Dynamic Decision Engine assigns <strong>{ov['decision'].upper()}</strong>.<br>"
            f"<strong>Supporting Evidence:</strong> {ov['reason']}<br>"
            f"<strong>Business Impact:</strong> Current night contribution margin is {fmt_inr(ov['total_cm'], 0) if ov['total_cm'] is not None else 'N/A'} ({fmt_inr(ov['cm_per_order'], 2) if ov['cm_per_order'] is not None else 'N/A'}/order). "
            f"Per-city evaluation prevents strong markets from hiding weak ones.<br>"
            f"<strong>Next Action:</strong> {ov['next_action']}",
            tone="pos" if ov["decision"] == "Continue" else ("warn" if ov["decision"] == "Modify" else "neg"),
        )

    section_heading("Structured Evidence & Explainability (Overall Network)")
    for blk in ov["evidence_blocks"]:
        note_panel(
            f"{blk['dimension']} — Recommendation: {blk['recommendation']}",
            f"<strong>Finding:</strong> {blk['finding']}<br>"
            f"<strong>Evidence:</strong> {blk['evidence']}<br>"
            f"<strong>Business Impact:</strong> {blk['impact']}<br>"
            f"<strong>Next Action:</strong> {blk['next_action']}",
            tone="accent",
        )

    with st.expander("Overall Network Modify / Stop Financial & Risk Summary", expanded=True):
        st.markdown(f"**Evidence Supporting `{ov['decision']}`:** {ov['reason']}")
        st.markdown(
            f"**Relevant KPIs:** Night Orders = `{ov['orders']:,}` | Night CM/Order = `{fmt_inr(ov['cm_per_order'], 2) if ov['cm_per_order'] is not None else 'N/A'}` | "
            f"Repeat Rate = `{f'{ov['repeat_rate_pct']:.2f}%' if ov['repeat_rate_pct'] is not None else 'N/A'}` | Composite Score = `{ov['composite_score']:.1f}/100`."
        )
        st.markdown(
            f"**Financial Implications:** Active-slice night contribution is `{fmt_inr(ov['total_cm'], 0) if ov['total_cm'] is not None else 'N/A'}` across `{ov['orders']:,}` night orders. "
            "*(Official full-network reference: restoring the ₹25 night delivery fee saves ~₹3.94L in waived fees across 15,754 free-delivery orders; consolidating 4 low-density Hyderabad/Gurugram stores saves ₹5.15L across 56 nights — ~₹9.09L combined 8-week P&L opportunity.)*"
        )
        st.markdown("**Actionable Improvements:** " + " | ".join(ov.get("all_actions", [ov["next_action"]])))

    note_panel(
        "Key Risks & Uncertainties",
        "1) Removing free delivery may reduce order frequency by ~13–15% (symmetric to observed +14.85% lift), requiring monitoring of net retention.<br>"
        "2) Consolidating Hyderabad and Gurugram dark stores assumes riders can cover slightly wider midnight radii without violating the 15-minute SLA.",
        tone="warn",
    )
