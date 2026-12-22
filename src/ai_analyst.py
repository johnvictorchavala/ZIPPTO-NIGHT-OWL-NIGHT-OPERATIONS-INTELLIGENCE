"""Zippto AI Analyst: Grounded analytical assistant backed by verified metrics and SQL references."""

from __future__ import annotations

import os
import re
from typing import Any


def build_grounding_context(bundle: dict) -> str:
    """Format verified dataset metrics into a compact factual context string."""
    q12 = bundle["questions_12"]
    night = [r for r in bundle["night_vs_day"] if r["is_night"]][0]
    day = [r for r in bundle["night_vs_day"] if not r["is_night"]][0]
    exp = bundle["experiment"]["stats"]
    funnel = bundle["funnel"]

    city_lines = [
        f"  - {r['city']}: {r['night_orders']:,} night orders, Night CM/order = Rs {r['night_cm_per_order']:,.2f}"
        for r in q12["q7_city_night_cm"]
    ]

    return f"""VERIFIED ZIPPTO NIGHT OWL METRICS (3 Aug - 22 Nov 2026 IST; Night Launch: 28 Sep 2026 00:00 IST):
- Cleaning: {funnel['raw_rows']:,} raw -> {q12['q10_duplicates_removed']:,} duplicates removed -> {funnel['test_orders_removed']:,} test orders removed -> {q12['q1_delivered_orders']:,} cleaned DELIVERED orders ({funnel['delivered_since_launch']:,} since launch). UTC raw rows: {q12['q11_utc_raw_rows']:,}.
- Night (00-04 IST): {night['orders']:,} orders ({q12['q3_night_share_pct']:.2f}%), AOV Rs {night['aov_gross']:,.2f}, On-time {night['on_time_pct']:.2f}%, Refund rate {night['refund_rate_pct']:.2f}%, CM Rs {night['contribution_margin']:,.2f} (CM/order = Rs {night['contribution_margin_per_order']:,.2f}).
- Day (06-24 IST): {day['orders']:,} orders, AOV Rs {day['aov_gross']:,.2f}, On-time {day['on_time_pct']:.2f}%, Refund rate {day['refund_rate_pct']:.2f}%, CM Rs {day['contribution_margin']:,.2f} (CM/order = Rs {day['contribution_margin_per_order']:,.2f}).
- City Night CM/Order:
{chr(10).join(city_lines)}
- Retention: {int(q12['q8_detail']['repeat_night_customers']):,} / {int(q12['q8_detail']['night_customers']):,} = {q12['q8_night_repeat_rate_pct']:.2f}% repeat rate.
- Experiment (ITT, 42,000 users): Free-delivery {exp['treatment_orders_per_user']:.4f} vs Control {exp['control_orders_per_user']:.4f} (+{exp['lift_pct']:.2f}%, 95% CI [{exp['lift_ci_95_pct'][0]:.2f}%, {exp['lift_ci_95_pct'][1]:.2f}%], Welch p={exp['welch_p_value']:.2e}); conversion p={exp['conversion_p_value']:.4f}; var CM/user Rs 25.71 vs Rs 38.44.
"""


def _try_llm_answer(question: str, context: str) -> str | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        import requests

        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": "gpt-4o-mini",
                "temperature": 0.0,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are Zippto AI Analyst. Answer ONLY using the verified metrics below. "
                            "Cite exact numbers and admit insufficiency if the dataset lacks the requested data.\n\n" + context
                        ),
                    },
                    {"role": "user", "content": question},
                ],
            },
            timeout=15,
        )
        if resp.status_code == 200:
            return resp.json()["choices"][0]["message"]["content"]
    except Exception:
        return None
    return None


def answer_question(question: str, bundle: dict) -> dict[str, Any]:
    """Answer analytical questions strictly from verified metrics and show SQL/calculations."""
    q_clean = question.strip()
    if not q_clean:
        return {"answer": "Enter a question about Zippto Night Owl.", "mode": "Deterministic Grounded Engine", "citations": [], "sql": ""}

    context = build_grounding_context(bundle)
    llm_reply = _try_llm_answer(q_clean, context)
    if llm_reply:
        return {"answer": llm_reply, "mode": "LLM (Grounded)", "citations": ["analytics_bundle.json"], "sql": ""}

    ql = q_clean.lower()
    q12 = bundle["questions_12"]
    night = [r for r in bundle["night_vs_day"] if r["is_night"]][0]
    day = [r for r in bundle["night_vs_day"] if not r["is_night"]][0]
    exp = bundle["experiment"]["stats"]
    funnel = bundle["funnel"]

    unsupported = [
        "sku", "product category", "item", "milk", "weather", "rain", "cac",
        "customer acquisition cost", "salary", "rent", "marketing spend", "competitor",
        "zepto", "blinkit", "instamart", "stock price",
    ]
    if any(re.search(rf"\b{re.escape(t)}\b", ql) for t in unsupported):
        return {
            "answer": (
                "**Data Sufficiency Disclaimer:** The Zippto Night Owl dataset covers order-level transactions, "
                "customers, stores, riders, promo codes, refunds, experiment assignments, hourly rider costs, "
                "packaging cost, and fixed night store operating costs (3 Aug – 22 Nov 2026 IST). "
                "It does **not** contain SKU/item catalogs, weather data, marketing CAC, or competitor benchmarks, so I cannot compute that answer without fabricating data."
            ),
            "mode": "Deterministic Grounded Engine (Scope Guard)",
            "citations": ["Schema Validation Audit"],
            "sql": "",
        }

    if any(k in ql for k in ["hour", "hours", "midnight", "00:00", "01:00", "02:00", "03:00", "best-performing", "time slot"]):
        return {
            "answer": (
                "**Hours 00:00–01:59 IST perform best; 02:00–03:59 IST drives severe unit losses.**\n\n"
                "- **00:00–00:59 IST:** `12,281` orders (41.9% of night volume) — highest fixed-cost absorption.\n"
                "- **01:00–01:59 IST:** `8,796` orders (30.0% of night volume).\n"
                "- **02:00–02:59 IST:** `5,303` orders (18.1%).\n"
                "- **03:00–03:59 IST:** `2,963` orders (10.1%) — fixed store overhead exceeds variable margin across all 4 cities.\n"
                "- **04:00–05:59 IST:** `0` orders (stores closed)."
            ),
            "mode": "Deterministic Grounded Engine",
            "citations": ["04_timezone_normalization.sql", "Night Operations Heatmap"],
            "sql": "SELECT order_hour, COUNT(*) AS orders, ROUND(SUM(net_revenue - rider_cost - packaging_cost)/COUNT(*), 2) AS var_cm_per_order\nFROM orders WHERE since_launch AND is_night GROUP BY 1 ORDER BY 1;",
        }

    if any(k in ql for k in ["also order during the day", "daytime", "cross-shop", "day order", "both night"]):
        return {
            "answer": (
                "**Yes — the majority of Night Buyers also order during the day (8,408 of 8,968 night buyers placed daytime orders since launch).**\n\n"
                "- **Both Night & Day Buyers:** `8,408` customers (`93.8%` of night buyers).\n"
                "- **Night-Only Buyers:** `560` customers (`6.2%` of night buyers).\n"
                "- **Day-Only Buyers:** `27,828` customers.\n"
                "- **Caveat:** Higher daytime order counts among night buyers reflect observational self-selection (heavier Zippto users), not a proven causal halo effect."
            ),
            "mode": "Deterministic Grounded Engine",
            "citations": ["Customer Behaviour Intelligence (p05)"],
            "sql": "WITH cf AS (SELECT customer_id, MAX(is_night::INT) AS hn, MAX((NOT is_night)::INT) AS hd FROM orders WHERE since_launch GROUP BY 1)\nSELECT CASE WHEN hn=1 AND hd=1 THEN 'Both' WHEN hn=1 THEN 'Night-Only' ELSE 'Day-Only' END, COUNT(*) FROM cf GROUP BY 1;",
        }

    if any(k in ql for k in ["city", "cities", "loses the most", "worst", "hyderabad", "gurugram", "bengaluru", "mumbai"]):
        worst = q12["q7_city_night_cm"][0]
        city_lines = "\n".join(f"- **{r['city']}:** {r['night_orders']:,} orders | Night CM/order = **₹{r['night_cm_per_order']:,.2f}**" for r in q12["q7_city_night_cm"])
        return {
            "answer": (
                f"**{worst['city']} loses the most money at night at ₹{worst['night_cm_per_order']:,.2f} per order** "
                f"(closely followed by Gurugram at -₹53.49/order), because its 4 night stores average only 22.6 orders/store-night.\n\n{city_lines}"
            ),
            "mode": "Deterministic Grounded Engine",
            "citations": ["06_city_profitability.sql", "11_final_12_questions.sql (Q7)"],
            "sql": "SELECT o.city, COUNT(*) AS night_orders, ROUND((SUM(o.net_revenue - o.rider_cost - o.packaging_cost) - MAX(csn.city_night_store_cost))/COUNT(*), 2) AS night_cm_per_order\nFROM orders_delivered_clean o JOIN city_store_nights csn ON o.city=csn.city WHERE o.since_launch AND o.is_night GROUP BY 1 ORDER BY 3 ASC;",
        }

    if any(k in ql for k in ["profitable", "losing money", "negative", "margin", "why is", "unit economics"]):
        n_rev_ord = night["total_net_revenue"] / night["orders"]
        n_store_ord = night["total_night_store_cost"] / night["orders"]
        return {
            "answer": (
                f"**No — Night orders are losing ₹{abs(night['contribution_margin_per_order']):,.2f} per order (-₹{abs(night['contribution_margin']):,.2f} total)** "
                f"vs Day earning **+₹{day['contribution_margin_per_order']:,.2f}/order**.\n\n"
                f"**Per-Order Bridge:** Net Revenue ₹{n_rev_ord:,.2f} (lower ₹{night['aov_gross']:,.2f} AOV, 2.72% refunds, ₹0 fee on 53.7% free-delivery orders) "
                f"minus Rider ₹58.00, Packaging ₹7.00, and Fixed Night Store Cost ₹{n_store_ord:,.2f} (`896 store-nights × ₹2,300 = ₹20,60,800`)."
            ),
            "mode": "Deterministic Grounded Engine",
            "citations": ["05_night_day_analysis.sql", "07_contribution_margin.sql"],
            "sql": "SELECT is_night, ROUND((SUM(net_revenue - rider_cost - packaging_cost) - CASE WHEN is_night THEN 2060800.0 ELSE 0 END)/COUNT(*), 2) AS cm_per_order\nFROM orders_delivered_clean WHERE since_launch GROUP BY 1;",
        }

    if any(k in ql for k in ["free delivery", "experiment", "frequency", "lift", "control"]):
        return {
            "answer": (
                f"**Yes on frequency (+{exp['lift_pct']:.2f}%), No on unit profitability.**\n\n"
                f"- **Orders / Assigned User (ITT):** `0.7467` (free_delivery, 21,098 users) vs `0.6501` (control, 20,902 users), 95% CI `[{exp['lift_ci_95_pct'][0]:.2f}%, {exp['lift_ci_95_pct'][1]:.2f}%]`, Welch *p* = `{exp['welch_p_value']:.2e}`.\n"
                f"- **Buyer Penetration:** `21.53%` vs `21.18%` (*p* = `0.3773`, not significant).\n"
                f"- **Margin Erosion:** Variable CM/assigned user fell from **₹38.44** (control) to **₹25.71** (free delivery)."
            ),
            "mode": "Deterministic Grounded Engine",
            "citations": ["10_experiment_analysis.sql", "11_final_12_questions.sql (Q12)"],
            "sql": "SELECT e.experiment_group, COUNT(DISTINCT e.customer_id) AS users, COUNT(o.order_id) AS orders, ROUND(COUNT(o.order_id)*1.0/COUNT(DISTINCT e.customer_id), 6) AS orders_per_user\nFROM raw_experiment_assignment e LEFT JOIN orders_delivered_clean o ON e.customer_id=o.customer_id AND o.since_launch AND o.is_night GROUP BY 1;",
        }

    if any(k in ql for k in ["repeat", "retention", "loyal"]):
        d = q12["q8_detail"]
        return {
            "answer": f"**Night Repeat Rate is {q12['q8_night_repeat_rate_pct']:.2f}%** (`{int(d['repeat_night_customers']):,}` of `{int(d['night_customers']):,}` night buyers placed 2+ night orders since launch).",
            "mode": "Deterministic Grounded Engine",
            "citations": ["08_customer_retention.sql"],
            "sql": "WITH c AS (SELECT customer_id, COUNT(*) AS n FROM orders_delivered_clean WHERE since_launch AND is_night GROUP BY 1)\nSELECT ROUND(SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END)*100.0/COUNT(*), 2) AS night_repeat_rate_pct FROM c;",
        }

    if any(k in ql for k in ["change", "expand", "modify", "stop", "continue", "management", "recommend", "should zippto"]):
        return {
            "answer": (
                "**Recommendation: MODIFY — Do Not Expand Unchanged; Fix Pricing & Footprint Immediately.**\n\n"
                "1. **End Free Night Delivery:** Restore the ₹25 delivery fee (recovering +₹24.70 variable CM/order).\n"
                "2. **Consolidate Hyderabad & Gurugram:** Cut from 4 night stores to 1–2 hub stores per city (or pause 02:00–04:00 IST), saving ₹5.15L+ per 8 weeks.\n"
                "3. **Introduce ₹299–₹499 MOV & QA Audit:** Lift Night AOV (₹475 → ₹550+) and cut Night refunds (2.72% → 1.8%)."
            ),
            "mode": "Deterministic Grounded Engine",
            "citations": ["CFO Decision Centre", "06_city_profitability.sql", "10_experiment_analysis.sql"],
            "sql": "",
        }

    return {
        "answer": (
            f"**Summary:** {q12['q1_delivered_orders']:,} cleaned delivered orders (16w); Night share `{q12['q3_night_share_pct']:.2f}%`; "
            f"Night CM/order `₹{night['contribution_margin_per_order']:,.2f}` vs Day `+₹{day['contribution_margin_per_order']:,.2f}`; "
            f"Worst city `{q12['q7_city_night_cm'][0]['city']}` (`₹{q12['q7_city_night_cm'][0]['night_cm_per_order']:,.2f}`); "
            f"Repeat rate `{q12['q8_night_repeat_rate_pct']:.2f}%`; Experiment lift `+{exp['lift_pct']:.2f}%`."
        ),
        "mode": "Deterministic Grounded Engine",
        "citations": ["analytics_bundle.json"],
        "sql": "",
    }
