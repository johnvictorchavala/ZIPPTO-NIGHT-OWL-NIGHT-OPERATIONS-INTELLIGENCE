"""Dedicated Page: The 12 Required Business Questions (Immune to Global Dashboard Filters)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.widgets import fmt_inr, note_panel, section_heading
from src.config import SQL_DIR
from src.metrics import GlobalFilter


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    q12 = bundle["questions_12"]
    night_aov = [r for r in q12["q4_aov"] if r["segment"] == "Night"][0]["aov_gmv"]
    day_aov = [r for r in q12["q4_aov"] if r["segment"] == "Day"][0]["aov_gmv"]
    night_ot = [r for r in q12["q5_ontime_pct"] if r["segment"] == "Night"][0]["on_time_pct"]
    day_ot = [r for r in q12["q5_ontime_pct"] if r["segment"] == "Day"][0]["on_time_pct"]
    night_cm = [r for r in q12["q6_cm_per_order"] if r["segment"] == "Night"][0]["contribution_margin_per_order"]
    day_cm = [r for r in q12["q6_cm_per_order"] if r["segment"] == "Day"][0]["contribution_margin_per_order"]
    night_rr = [r for r in q12["q9_refund_rate"] if r["segment"] == "Night"][0]["refund_rate_pct"]
    day_rr = [r for r in q12["q9_refund_rate"] if r["segment"] == "Day"][0]["refund_rate_pct"]
    worst_c = q12["q7_city_night_cm"][0]
    exp_free = [r for r in q12["q12_experiment"] if r["experiment_group"] == "free_delivery"][0]
    exp_ctrl = [r for r in q12["q12_experiment"] if r["experiment_group"] == "control"][0]

    section_heading("The 12 Required Business Questions & Verified SQL Answers")
    note_panel(
        "Official Definition Lock",
        "Per project specifications, the 12 official answers below always use the complete cleaned dataset, IST timestamps, "
        "since-launch window (28 Sep 2026 00:00 IST+), full store-night grid, and all 42,000 assigned experiment users — sidebar filters never alter these denominators.",
        tone="accent",
    )

    city_rank_str = " | ".join(f"#{r['rank']} {r['city']}: {fmt_inr(r['net_gmv'], 2)}" for r in q12["q2_net_gmv_by_city"])

    items = [
        (1, "How many delivered orders are there after cleaning across all 16 weeks?", f"{q12['q1_delivered_orders']:,}",
         "SELECT COUNT(*) AS delivered_orders FROM orders_delivered_clean;",
         "Deduplicated 3,702 rows, removed 900 unique test orders and 8,661 cancelled orders, and linked 10,005 -R refund rows.",
         "Establishes a clean 16-week baseline of 316,981 fulfilled deliveries."),
        (2, "Net GMV (GMV minus refunds) by city since launch, ranked.", city_rank_str,
         "SELECT ROW_NUMBER() OVER (ORDER BY SUM(net_gmv) DESC) AS rank, city, ROUND(SUM(net_gmv), 2) AS net_gmv FROM orders_delivered_clean WHERE since_launch GROUP BY city ORDER BY net_gmv DESC;",
         "Filtered to >= 2026-09-28 00:00 IST and subtracted parent-linked refund amounts.",
         "Bengaluru and Mumbai generate 64.4% of total post-launch Net GMV."),
        (3, "Share of orders since launch that are night orders (%).", f"{q12['q3_night_share_pct']:.2f}% (29,343 / 173,726)",
         "SELECT ROUND(SUM(CASE WHEN is_night THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 4) AS night_order_share_pct FROM orders_delivered_clean WHERE since_launch;",
         "Night defined strictly as 00:00–03:59:59 IST on/after 28 Sep 2026.",
         "Midnight-to-4 AM already captures nearly 1 in 6 orders since launch."),
        (4, "Average order value (GMV) of night and day orders since launch.", f"Night: {fmt_inr(night_aov, 2)} | Day: {fmt_inr(day_aov, 2)}",
         "SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment, ROUND(AVG(gmv), 2) AS aov_gmv FROM orders_delivered_clean WHERE since_launch GROUP BY is_night;",
         "Mean gross GMV per cleaned delivered order since launch.",
         "Night baskets are ₹100.22 smaller than Day, limiting gross margin dollars per trip."),
        (5, "On-time percentage for night and day orders since launch.", f"Night: {night_ot:.2f}% | Day: {day_ot:.2f}%",
         "SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment, ROUND(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100, 2) AS on_time_pct FROM orders_delivered_clean WHERE since_launch GROUP BY is_night;",
         "Share of delivered orders with delivered_minutes <= promised_minutes (15m night vs 10m day).",
         "Empty midnight roads allow strong SLA compliance despite fewer active riders."),
        (6, "Contribution margin per order for night and day orders since launch (including store-nights with zero orders).", f"Night: {fmt_inr(night_cm, 2)} | Day: +{fmt_inr(day_cm, 2)}",
         "WITH sn AS (SELECT COUNT(*) * 2300.0 AS nsc FROM raw_stores CROSS JOIN range(DATE '2026-09-28', DATE '2026-11-23', INTERVAL '1 day') WHERE night_enabled) SELECT is_night, ROUND((SUM(net_revenue - rider_cost - packaging_cost) - CASE WHEN is_night THEN MAX(nsc) ELSE 0 END)/COUNT(*), 2) AS cm_per_order FROM orders_delivered_clean, sn WHERE since_launch GROUP BY is_night;",
         "0.22 * (Net GMV - discount) + delivery fee minus rider cost, ₹7 packaging, and all 896 night store-nights (₹20,60,800).",
         "Every night order currently loses ₹24.36 on average while daytime orders earn +₹94.88."),
        (7, "Which city has the most negative contribution margin per night order?", f"{worst_c['city']} ({fmt_inr(worst_c['night_cm_per_order'], 2)} / order)",
         "SELECT o.city, ROUND((SUM(o.net_revenue - o.rider_cost - o.packaging_cost) - MAX(csn.city_night_store_cost)) / COUNT(*), 2) AS night_cm_per_order FROM orders_delivered_clean o JOIN city_store_nights csn ON o.city = csn.city WHERE o.since_launch AND o.is_night GROUP BY o.city ORDER BY night_cm_per_order ASC;",
         "Included all 224 night-enabled store-nights per city (4 stores × 56 nights × ₹2,300).",
         "Hyderabad (~22.6 orders/store-night) and Gurugram (~23.4) suffer severe fixed-cost under-absorption."),
        (8, "Night repeat rate: percentage of customers with a night order since launch who placed two or more night orders.", f"{q12['q8_night_repeat_rate_pct']:.2f}% (7,687 / 8,968)",
         "WITH c AS (SELECT customer_id, COUNT(*) AS cnt FROM orders_delivered_clean WHERE since_launch AND is_night GROUP BY 1) SELECT ROUND(SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS repeat_rate_pct FROM c;",
         "Customer-level count of delivered night orders since 28 Sep 2026.",
         "High repeat habit confirms customers value the service even without blanket discounts."),
        (9, "Refund rate (refunded GMV as a percentage of GMV) for night and day orders since launch.", f"Night: {night_rr:.2f}% | Day: {day_rr:.2f}%",
         "SELECT is_night, ROUND(SUM(refund_amount) * 100.0 / SUM(gmv), 2) AS refund_rate_pct FROM orders_delivered_clean WHERE since_launch GROUP BY is_night;",
         "Linked -R refund rows by parent order_id to prevent +6h timestamp misclassification.",
         "Night refund rate is 1.5× higher than Day, indicating quality/picking gaps on night shifts."),
        (10, "How many duplicate order rows were removed?", f"{q12['q10_duplicates_removed']:,}",
         "SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed FROM raw_orders;",
         "340,249 raw rows minus 336,547 unique order_ids (1,133 exact + 2,569 cross-system duplicates).",
         "Prevented double-counting revenue and order counts across legacy_pos and app feeds."),
        (11, "How many raw rows have timestamps in UTC?", f"{q12['q11_utc_raw_rows']:,}",
         "SELECT COUNT(*) AS raw_utc_rows FROM raw_orders WHERE RIGHT(created_at, 1) = 'Z';",
         "Identified ISO-8601 UTC suffix 'Z' across 100% of legacy_pos rows.",
         "Shifting UTC +05:30 to IST prevented ~30% of raw data from misaligning Night/Day windows."),
        (12, "Experiment: night orders per assigned user in free-delivery and control groups since launch, including percentage lift.", f"Free Delivery: {exp_free['night_orders_per_assigned_user']:.4f} | Control: {exp_ctrl['night_orders_per_assigned_user']:.4f} | Lift: +{exp_free['lift_pct']:.2f}%",
         "WITH u AS (SELECT e.customer_id, e.experiment_group, COUNT(o.order_id) AS n FROM raw_experiment_assignment e LEFT JOIN orders_delivered_clean o ON e.customer_id = o.customer_id AND o.since_launch AND o.is_night GROUP BY 1, 2) SELECT experiment_group, COUNT(*) AS assigned_users, SUM(n) AS night_orders, ROUND(AVG(n), 6) AS orders_per_user FROM u GROUP BY 1;",
         "ITT denominator uses all 42,000 assigned users (21,098 treatment; 20,902 control); Welch p = 1.66e-10.",
         "Waiving the ₹25 delivery fee increased order frequency (+14.85%) but destroyed variable contribution margin."),
    ]

    ans_df = pd.DataFrame([
        {"Q#": f"Q{num}", "Business Question": q, "Verified Answer": ans, "SQL Query": sql, "Methodology": meth, "Interpretation": interp}
        for num, q, ans, sql, meth, interp in items
    ])
    st.dataframe(ans_df[["Q#", "Business Question", "Verified Answer", "Methodology"]], width="stretch", hide_index=True)
    st.download_button(
        "Download 12 Answers Table (CSV)",
        ans_df.to_csv(index=False).encode("utf-8"),
        "zippto_12_questions_answer_table.csv",
        "text/csv",
        key="q12_csv_dl",
    )

    for num, q, ans, sql, meth, interp in items:
        with st.container():
            st.markdown(f"**Q{num}. {q}** — `{ans}`")
            st.caption(f"Methodology: {meth} | Interpretation: {interp}")
            with st.expander(f"SQL Query (Q{num})"):
                st.code(sql, language="sql")

    with st.expander("Full 11_final_12_questions.sql"):
        st.code((SQL_DIR / "11_final_12_questions.sql").read_text(encoding="utf-8"), language="sql")
