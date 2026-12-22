"""Structured interactive explanations for KPIs, alerts, business terms, and BI Learning Mode."""

from __future__ import annotations

import streamlit as st

METRIC_EXPLANATIONS: dict[str, dict[str, str]] = {
    "Cleaned Delivered Orders (16 Wks)": {
        "what_it_means": "Total completed grocery deliveries across all 16 weeks after removing duplicate records, QA test orders, and cancelled orders.",
        "how_calculated": "Count distinct `order_id` where `is_test = FALSE` and `status = 'DELIVERED'` across 3 Aug – 22 Nov 2026 IST.",
        "why_it_matters": "Provides an accurate, uninflated denominator of real fulfilled customer demand before evaluating revenue or costs.",
        "how_to_interpret": "Higher volume indicates operational scale, but volume alone can mask unit-margin losses if unprofitable orders grow.",
        "real_example": "Raw `orders.csv` had 340,249 rows. After removing 3,702 duplicates, 900 test orders, 8,661 cancelled orders, and separating 10,005 `-R` refund rows, exactly 316,981 delivered orders remain (173,726 since the 28 Sep launch).",
        "decision_influence": "Prevents management from sizing warehouse capacity or rider shifts on duplicate or cancelled order counts.",
    },
    "Night Orders (Slice)": {
        "what_it_means": "Completed orders placed between 00:00:00 and 03:59:59 IST on or after the 28 September 2026 launch.",
        "how_calculated": "Count of cleaned delivered orders with `EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3` and `created_at_ist >= 2026-09-28`.",
        "why_it_matters": "Measures actual customer demand during the midnight-to-4 AM shift when night rider premiums and store fixed costs apply.",
        "how_to_interpret": "Healthy night volume must be evaluated per dark store per night (store utilization), not only in aggregate.",
        "real_example": "Across 56 nights, Zippto delivered 29,343 night orders (16.89% of post-launch orders) — averaging 45.0 orders/store-night in Bengaluru vs 22.6 in Hyderabad.",
        "decision_influence": "Determines which stores have enough midnight density to justify staying open past midnight.",
    },
    "Net GMV (Since Launch)": {
        "what_it_means": "Total Gross Merchandise Value of delivered orders since launch after subtracting customer refunds.",
        "how_calculated": "`SUM(gmv) - SUM(ABS(refund_gmv))` where `-R` refund rows are matched back to their parent `DELIVERED` order by `order_id`.",
        "why_it_matters": "Reflects true retained merchandise value; gross GMV overstates revenue when spoilage or missing-item refunds occur.",
        "how_to_interpret": "Compare Net GMV against Gross GMV and Contribution Margin to see whether top-line scale converts into profit.",
        "real_example": "Since launch, Gross GMV was ₹9.70 Cr minus ₹18.83L in linked refunds, yielding ₹9.51 Cr Net GMV (led by Bengaluru at ₹3.21 Cr).",
        "decision_influence": "Guides regional capital allocation and quality-control audits in high-refund hubs.",
    },
    "Night CM / Order": {
        "what_it_means": "Average profit or loss left over from each midnight order after paying variable order costs and fixed night store overhead.",
        "how_calculated": "`(SUM(0.22 × (Net GMV − Discount) + Delivery Fee) − Rider Cost − Packaging − Night Store Fixed Cost) ÷ Night Orders`, including all 896 night-enabled store-nights.",
        "why_it_matters": "The single most important financial health metric — it tells the CFO whether each midnight order makes or burns cash.",
        "how_to_interpret": "Positive (> ₹0) means the night shift funds itself; negative (< ₹0) means scaling volume under current rules increases losses.",
        "real_example": "Night orders earn ~₹110.87 net revenue/order on average, but pay ₹58.00 rider + ₹7.00 packaging + ₹70.23 allocated fixed store cost = **-₹24.36/order**.",
        "decision_influence": "Directly drives the Continue / Modify / Stop decision on pricing, delivery fees, and store hours.",
    },
    "Day CM / Order": {
        "what_it_means": "Average contribution margin earned on daytime orders (06:00–23:59 IST) after goods margin, discounts, fees, rider payouts, and packaging.",
        "how_calculated": "`SUM(0.22 × (Net GMV − Discount) + Delivery Fee − Rider Cost − Packaging) ÷ Day Orders`.",
        "why_it_matters": "Acts as the internal profitability benchmark showing how Zippto's core quick-commerce engine performs under normal costs.",
        "how_to_interpret": "The spread between Day (`+₹94.88`) and Night (`-₹24.36`) quantifies the exact economic penalty of midnight operations.",
        "real_example": "Across 144,383 daytime orders since launch, Zippto generated +₹1.37 Cr in contribution margin (+₹94.88/order) thanks to ₹575.30 AOV and ₹34 core rider cost.",
        "decision_influence": "Establishes the unit-margin target and shows whether daytime profits are subsidizing night losses.",
    },
    "Night Repeat Rate": {
        "what_it_means": "Percentage of night customers who returned to place two or more midnight orders since launch.",
        "how_calculated": "`(Unique customers with >= 2 night orders ÷ Unique customers with >= 1 night order) × 100`.",
        "why_it_matters": "Separates genuine product-market fit from one-time novelty curiosity.",
        "how_to_interpret": "Above 50–60% indicates strong habit formation; below 30% indicates users try the service once and churn.",
        "real_example": "Of 8,968 night buyers since launch, 7,687 ordered 2+ times (**85.72% repeat rate**), averaging 3.27 night orders per active user.",
        "decision_influence": "Convinces leadership NOT to kill Night Owl outright, because loyal customers will likely pay a fair delivery fee.",
    },
    "On-Time % (Night | Day)": {
        "what_it_means": "Share of delivered orders arriving within their promised SLA minutes (`delivered_minutes <= promised_minutes`).",
        "how_calculated": "`AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) × 100`.",
        "why_it_matters": "Quick-commerce retention depends on reliability; poor SLA drives cancellations and refunds.",
        "how_to_interpret": "Compare alongside promised SLA window (Night promises 15 min vs Day's tighter 10 min).",
        "real_example": "Night achieves **80.31%** on-time delivery vs Day's **66.58%** (+13.73 pp higher), aided by zero road traffic and a 15-minute promise.",
        "decision_influence": "Confirms fulfillment speed is not the problem at night — pricing and store density are.",
    },
    "Refund Rate (All | Night)": {
        "what_it_means": "Percentage of gross GMV returned to customers via `-R` refund adjustments.",
        "how_calculated": "`(SUM(ABS(refund_gmv)) ÷ SUM(gmv)) × 100` with refunds linked to their parent order timestamp.",
        "why_it_matters": "Measures picking accuracy, cold-chain freshness, and revenue leakage.",
        "how_to_interpret": "A rate substantially higher at night than during the day points to night-shift operational QA issues.",
        "real_example": "Night refund rate is **2.72%** (₹3.79L refunded) vs Day's **1.81%** — 1.5× higher despite lighter order volume.",
        "decision_influence": "Triggers night-shift inventory freshness audits and pre-dispatch verification checks.",
    },
    "Experiment Lift (ITT)": {
        "what_it_means": "Causal percentage increase in night orders per assigned user caused by waiving the ₹25 night delivery fee.",
        "how_calculated": "`((Treatment Orders/Assigned User − Control Orders/Assigned User) ÷ Control Orders/Assigned User) × 100` across all 42,000 randomized users.",
        "why_it_matters": "Tests whether free delivery profitably grows midnight demand or merely subsidizes existing orders.",
        "how_to_interpret": "Evaluate both statistical significance (p < 0.05) AND incremental variable contribution margin per user.",
        "real_example": "Free delivery lifted orders/user by **+14.85%** (0.7467 vs 0.6501, p = 1.66e-10), yet variable CM per assigned user fell from **₹38.44 to ₹25.71**.",
        "decision_influence": "Supports immediately ending blanket ₹0 night delivery and testing high-MOV thresholds instead.",
    },
    "Alert 1: Night Unit Economics Deficit": {
        "what_it_means": "Warning triggered when Night Contribution Margin per order falls below ₹0.",
        "how_calculated": "Checks whether `(Net Revenue − Rider − Packaging − Store Fixed Cost) / Night Orders < 0`.",
        "why_it_matters": "Highlights ongoing cash burn that erodes company-wide EBITDA earned during the day.",
        "how_to_interpret": "Requires isolating fixed store-cost drag from variable unit-margin gaps.",
        "real_example": "Night lost -₹7,14,893 over 8 weeks (-₹24.36/order), offsetting ~5.2% of Day's +₹1.37 Cr contribution.",
        "decision_influence": "Signals CFO to pause expansion and restructure fees and store schedules.",
    },
    "Alert 2: Worst City Burn": {
        "what_it_means": "Identifies the city experiencing the deepest per-order contribution margin loss at night.",
        "how_calculated": "Ranks cities ascending by `(City Night Net Revenue − City Variable Costs − City Night Store Costs) ÷ City Night Orders`.",
        "why_it_matters": "Prevents network averages from hiding severe localized losses.",
        "how_to_interpret": "Cities below -₹50/order typically suffer from low store density rather than low customer quality.",
        "real_example": "Hyderabad loses **-₹54.67/order** (and Gurugram **-₹53.49/order**) because 4 night stores share only ~23 orders/night each.",
        "decision_influence": "Supports consolidating Hyderabad and Gurugram from 4 night stores to 1–2 hub stores.",
    },
    "Alert 3: Free-Delivery Margin Erosion": {
        "what_it_means": "Flags promotional experiments that increase order volume while reducing total contribution dollars.",
        "how_calculated": "Compares Variable CM per assigned user in treatment (`₹25.71`) vs control (`₹38.44`).",
        "why_it_matters": "Classic growth trap: celebrating a +14.85% order lift while quietly losing ₹12.73 per user.",
        "how_to_interpret": "Promos only create value if incremental gross margin dollars exceed the waived fee.",
        "real_example": "Free delivery cost ₹3.94L in waived ₹25 fees across 15,754 treatment orders while adding only +0.35 pp new night buyers (p = 0.377).",
        "decision_influence": "Justifies sunsetting universal free night delivery immediately.",
    },
}

LEARNING_CONCEPTS: dict[str, dict[str, str]] = {
    "Contribution Margin": {
        "plain_english": "How much money each order contributes toward covering company overhead after paying its direct fulfillment and store-shift costs.",
        "formula": "Net Revenue − Rider Cost − Packaging Cost − Applicable Store Operating Cost",
        "zippto_context": "Night orders earn ~₹110.87 net revenue but cost ₹135.23 in rider, packaging, and store-night overhead = -₹24.36 CM/order.",
    },
    "Customer Acquisition Cost (CAC)": {
        "plain_english": "The marketing or promotional cost spent to acquire one new paying customer.",
        "formula": "Total Acquisition Spend (or Waived Fees) ÷ New Customers Acquired",
        "zippto_context": "Note: Zippto's dataset does not include external ad spend CAC. However, in the free-delivery experiment, waiving ₹3.94L in fees acquired only +74 net incremental night buyers (p = 0.377, statistically noisy) — an unsustainable implicit promo cost.",
    },
    "Delivery Cost per Order": {
        "plain_english": "What the company pays the delivery rider per completed trip.",
        "formula": "Hourly Rider Payout Rate from `cost_rider_by_hour.csv`",
        "zippto_context": "Night riders earn ₹58/order (00:00–03:59 IST) — 70.6% higher than the ₹34 daytime core payout (06:00–21:59 IST).",
    },
    "Order Frequency": {
        "plain_english": "Average number of orders placed per customer over a given time period.",
        "formula": "Total Orders ÷ Active (or Assigned) Customers",
        "zippto_context": "Active night buyers average 3.27 night orders over 8 weeks; across all 42,000 assigned users, control placed 0.650 vs treatment 0.747.",
    },
    "Retention": {
        "plain_english": "How effectively a product keeps customers coming back after their first purchase.",
        "formula": "(Customers with 2+ Orders ÷ Customers with 1+ Orders) × 100, or Weekly Cohort Active %",
        "zippto_context": "85.72% of Zippto's night customers placed 2+ night orders — proving strong habit formation once users try midnight delivery.",
    },
    "Conversion": {
        "plain_english": "Percentage of eligible or exposed users who take a target action (e.g., placing at least one night order).",
        "formula": "(Users with >= 1 Night Order ÷ Assigned Users) × 100",
        "zippto_context": "In the RCT, 21.53% of free-delivery users placed >=1 night order vs 21.18% of control users (+0.35 pp, p = 0.3773 — not statistically significant).",
    },
    "Experiment Control vs Treatment": {
        "plain_english": "A randomized A/B test splitting users fairly into a baseline group (Control: ₹25 fee) and a test group (Treatment: ₹0 free delivery).",
        "formula": "Intent-to-Treat (ITT) keeps all 20,902 Control & 21,098 Treatment users in the denominator.",
        "zippto_context": "Comparing ordering users only would break randomization; ITT preserves unbiased causal comparison.",
    },
    "Statistical Significance": {
        "plain_english": "A mathematical check (p-value < 0.05) measuring whether an observed difference is likely real rather than random coin-flip noise.",
        "formula": "Welch t-test & 95% Confidence Interval on user-level order counts",
        "zippto_context": "The +14.85% order frequency lift is highly significant (p = 1.66e-10), but statistical significance does NOT mean financial profitability!",
    },
    "Profitability": {
        "plain_english": "Whether revenues exceed all direct and operating costs so the business generates sustainable net cash.",
        "formula": "Total Net Revenue − Total Variable Costs − Fixed Store Operating Costs",
        "zippto_context": "Zippto is strongly profitable during the day (+₹1.37 Cr CM) and unprofitable at night (-₹7.15L CM) under current pricing and store count.",
    },
}


def render_explanation_box(
    metric_key: str,
    active_value: str | None = None,
    active_scope: str | None = None,
) -> None:
    """Render the explanation card showing Active Slice Value + Official Baseline Reference."""
    info = METRIC_EXPLANATIONS.get(metric_key)
    if not info:
        return
    scope_block = ""
    if active_value is not None or active_scope is not None:
        scope_block = (
            f"<strong>Active Filtered Value:</strong> {active_value or 'See KPI card above'}<br>"
            f"<strong>Active Filter Scope:</strong> {active_scope or 'Global sidebar selection'}<br><br>"
        )
    st.markdown(
        f"""
        <div class="note-panel">
            <strong>Interactive Explanation: {metric_key}</strong><br><br>
            {scope_block}
            <strong>1. What it means:</strong> {info['what_it_means']}<br>
            <strong>2. How it is calculated:</strong> {info['how_calculated']}<br>
            <strong>3. Why it matters:</strong> {info['why_it_matters']}<br>
            <strong>4. How to interpret it:</strong> {info['how_to_interpret']}<br>
            <strong>5. Official Post-Launch Baseline Reference (28 Sep – 22 Nov 2026, All 4 Cities):</strong> {info['real_example']}<br>
            <strong>6. Decision it influences:</strong> {info['decision_influence']}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_learning_mode_panel() -> None:
    """Render the optional BI Learning Mode interactive concept explorer."""
    with st.expander("BI Learning Mode — Interactive Concept Guide (9 Core Concepts)", expanded=True):
        st.caption("Plain-language explanations of analytical concepts anchored to Zippto Night Owl's real metrics.")
        concept_name = st.selectbox(
            "Choose a Business Intelligence Concept to Learn",
            options=list(LEARNING_CONCEPTS.keys()),
            key="learning_concept_sel",
        )
        c = LEARNING_CONCEPTS[concept_name]
        st.markdown(
            f"""
            <div class="note-panel pos">
                <strong>{concept_name}</strong><br>
                <strong>Plain English:</strong> {c['plain_english']}<br>
                <strong>Formula:</strong> <code>{c['formula']}</code><br>
                <strong>In Zippto Night Owl:</strong> {c['zippto_context']}
            </div>
            """,
            unsafe_allow_html=True,
        )
