"""PRIVATE DEVELOPMENT PAGE: Interview Preparation & Technical Walkthrough.

Not exposed in public sidebar navigation. Accessible via URL query `?dev=interview`.
"""

from __future__ import annotations

import streamlit as st
from dashboard.components.widgets import note_panel, section_heading
from src.metrics import GlobalFilter


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Private Development Page: Technical & Business Interview Prep")
    note_panel(
        "Private Mode Notice",
        "This page is hidden from the public dashboard navigation and intended solely for candidate/engineer walkthrough preparation.",
        tone="warn",
    )

    sections = [
        ("1. Architecture Explanation",
         "Strict separation between raw immutable data (`data/raw/`), DuckDB SQL transformation (`sql/01–11`), pure analytical/decision modules (`src/`), and the Streamlit presentation layer (`dashboard/`). Heavy 340k-row CSVs are compiled once into columnar Parquet files (`orders_delivered.parquet`), giving sub-50ms DuckDB filter queries."),
        ("2. Data Cleaning & Subtle Trap Discoveries",
         "Three hidden traps were caught by profiling before querying: (a) 2,569 of the 3,702 duplicate `order_id`s were cross-system duplicates (`legacy_pos` UTC vs `app` IST with dirty city spellings); (b) all 102,224 `legacy_pos` rows were stamped in UTC (`...Z`), requiring +330m IST normalization; (c) all 10,005 `-R` refund rows are timestamped +6 hours after the parent order — filtering refunds by their own timestamp misclassifies 4,303 refunds across Night/Day."),
        ("3. Contribution Margin Accounting",
         "Followed `cost_sheet.json`: `Net Revenue = 0.22 * (Net GMV - Discount) + Delivery Fee`, avoiding double-counting discounts or refunds. Crucially, night store operating costs (₹2,300/night) were computed via a `CROSS JOIN` of all 16 night-enabled stores × 56 calendar nights (896 store-nights = ₹20,60,800) so zero-order store-nights are never dropped even under slices. Also included a 100% cash refund write-off sensitivity check (-₹34.44 vs -₹24.36)."),
        ("4. Experiment Methodology & Statistical Nuance",
         "Evaluated via strict Intent-to-Treat using all 42,000 assigned customers (`21,098` treatment vs `20,902` control). Although relative frequency lift is `+14.85%` (Welch t = 6.39, p = 1.66e-10), extensive-margin buyer penetration (`21.53%` vs `21.18%`, p = 0.3773) was flat, and waiving the ₹25 fee cut variable CM/assigned user from `₹38.44` to `₹25.71`."),
        ("5. Expected Interview Questions & Answers",
         "Q: Why not use `SELECT DISTINCT *` for deduplication? -> Because cross-system duplicates differ in timestamp format and city spelling; normalizing first reveals 0 true field conflicts.<br>"
         "Q: Why use assigned users instead of ordering users in Q12? -> Conditioning on post-treatment ordering introduces selection bias and overstates/distorts the causal ITT effect.<br>"
         "Q: Why Modify instead of Stop? -> 85.72% repeat rate + near-breakeven Bengaluru (-₹4.69/order) show genuine product-market fit; eliminating the ₹25 subsidy and consolidating Hyderabad/Gurugram flips unit economics positive."),
    ]
    for title, body in sections:
        note_panel(title, body, tone="accent")
