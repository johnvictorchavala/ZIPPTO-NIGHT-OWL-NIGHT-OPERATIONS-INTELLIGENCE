# Analytical Methodology — Zippto Night Owl

## 1. Time Window & Cohort Definitions
- **IST Normalization:** All timestamps are standardized to Indian Standard Time (`UTC+05:30`, no DST). Raw `legacy_pos` timestamps ending in `Z` are shifted `+330 minutes`; `app` timestamps are already in IST.
- **Night vs Day:** `Night` = `EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3` (`00:00:00–03:59:59 IST`). `Day` = all other hours (`06:00:00–23:59:59 IST`; dark stores have 0 orders during `04:00–05:59 IST`).
- **Since Launch:** Orders with `created_at_ist >= '2026-09-28 00:00:00'` (Weeks 9–16, covering 56 calendar days through `2026-11-22 23:59:33 IST`).

## 2. Financial & Unit Economics Formulas
- **Net GMV:** `GMV - Linked Refund Amount` (where `Linked Refund Amount = ABS(refund_gmv)` matched by `base_order_id`).
- **Net Revenue (`cost_sheet.json`):**
  $$\text{Net Revenue} = 0.22 \times (\text{Net GMV} - \text{Discount}) + \text{Delivery Fee}$$
  Discounts are deducted once inside the 22% goods margin base; refunds reduce GMV before the 22% margin rate. (A sensitivity check with 100% cash refund write-off is also computed in `analytics_bundle.json` and on Page 4.)
- **Variable Order Costs:** Hourly rider payout (`cost_rider_by_hour.csv`: ₹58 for 00–03h, ₹34 for 06–21h, ₹42 for 22–23h) + ₹7.00 packaging cost.
- **Fixed Night Store Cost:** Cross-join of all 16 `night_enabled = TRUE` stores × all 56 calendar nights (`896 × ₹2,300 = ₹2,060,800`). Using a calendar grid guarantees store-nights with zero orders are never omitted.
- **Contribution Margin:** $\text{Net Revenue} - \text{Rider Cost} - \text{Packaging Cost} - \text{Night Store Cost}$.

## 3. Experiment Methodology (Intent-to-Treat)
- Randomized 50/50 at the customer level (`21,098` `free_delivery` vs `20,902` `control`, balanced within ±0.5% across all 4 cities).
- Primary metric: `night_orders / assigned_users` (ITT denominator = all 42,000 assigned users, not merely ordering users, to prevent selection bias).
- Significance tested via two-sided Welch's *t*-test (`t = 6.3914, p = 1.66e-10`), Mann-Whitney *U* (`p = 0.0160`), Delta-method 95% CI for relative lift (`+14.85%`, `95% CI: 10.28%–19.43%`), and two-proportion *z*-test on extensive-margin night adoption (`21.53%` vs `21.18%`, `p = 0.3773`).
