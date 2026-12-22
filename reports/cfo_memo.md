# ZIPPTO NIGHT OWL — ONE-PAGE CFO MEMO & FULL ANALYTICAL REPORT

**To:** Chief Financial Officer, Chief Executive Officer, Head of Growth  
**From:** Zippto Operations & Analytics Team  
**Period:** 3 August 2026 – 22 November 2026 IST (Night Owl Launched 28 September 2026 00:00 IST)  
**Recommendation:** **MODIFY** (Dynamic Score: 60.0/100 | Confidence: High)

---

## One-Page CFO Decision Memo

### Continue / Modify / Stop Recommendation: **MODIFY IMMEDIATELY**
Zippto should **continue midnight-to-4 AM delivery in high-density cities (Bengaluru & Mumbai) with fee restoration**, while **consolidating or pausing underutilized night dark stores in Hyderabad and Gurugram**. Shutting down Night Owl network-wide would destroy an **85.72% repeat customer habit**; continuing unchanged with free delivery unnecessarily burns cash.

### Three Pieces of Numerical Evidence
1. **Unit Economics Deficit (`-₹24.36/order` Night vs `+₹94.88/order` Day):** Across 29,343 night orders since launch, Night lost **-₹7,14,893.05** (`₹58` rider + `₹7` packaging + `₹20,60,800` fixed store cost across 896 store-nights vs `₹475.08` Night AOV).
2. **City Concentration (`78.8%` of Losses in Two Cities):** **Hyderabad (`-₹54.67/order`)** and **Gurugram (`-₹53.49/order`)** average ~23 orders/store-night, whereas Bengaluru (`-₹4.69/order`) and Mumbai (`-₹12.34/order`) generate ~40–45 orders/store-night.
3. **Free-Delivery Experiment Destroyed Margin:** Waiving the ₹25 night fee lifted orders/assigned user by **+14.85%** (`0.7467` vs `0.6501`, *p* = `1.66e-10`), failed to acquire new buyers (`+0.35 pp`, *p* = `0.3773`), and cut variable CM/assigned user from **₹38.44 to ₹25.71**.

### Final Management Action
1. **End ₹0 Night Delivery Immediately:** Restore the ₹25 delivery fee (free only above ₹699 MOV).
2. **Consolidate Hyderabad & Gurugram Night Hubs:** Reduce 4 night stores per city to 1–2 hub stores (or restrict to 00:00–02:00 IST), cutting ₹5.15L+ in fixed store burn per 8-week cycle.
3. **Enforce ₹299 MOV & Night Shift Pick-Pack QA:** Lift Night AOV toward ₹550+ and reduce Night refund rate (`2.72%` vs Day `1.81%`).

---

## 1. Executive Summary
Across 16 weeks (`340,249` raw rows → `316,981` cleaned delivered orders), Night Owl scaled rapidly to **16.89%** of volume since launch (`29,343` orders; `80.31%` on-time; `85.72%` repeat rate) but incurs `-₹24.36/order` due to lower AOV, ₹58 rider payouts, fixed store overhead, and free-delivery subsidies.

## 2. Data Quality Findings
- Removed **3,702 duplicate `order_id` rows** (`1,133` exact + `2,569` cross-system `app`/`legacy_pos` duplicates with 0 field conflicts after normalization).
- Normalized **102,224 `legacy_pos` UTC timestamps (`...Z`)** to IST (`+05:30`); mapped 13 city spelling variants to 4 canonical cities.
- Excluded `900` unique test orders (`C_TEST_QA`) and `8,661` cancelled orders; linked all `10,005` `-R` refund rows via parent `order_id` (preventing 4,303 Night/Day misclassifications caused by +6h refund timestamps).

## 3. Unit Economics (Since Launch)
| Metric | Night (00–04 IST) | Day (06–24 IST) |
|---|---:|---:|
| Delivered Orders | 29,343 | 144,383 |
| Net GMV | ₹1,35,61,155.98 | ₹8,15,59,868.43 |
| AOV (Gross GMV) | ₹475.08 | ₹575.30 |
| On-Time % / Refund Rate | 80.31% / 2.72% | 66.58% / 1.81% |
| Net Revenue | ₹32,53,215.55 | ₹1,97,95,911.39 |
| Rider + Packaging | -₹19,07,295.00 | -₹60,96,429.84 |
| Night Store Cost (896 x ₹2,300) | -₹20,60,800.00 | ₹0.00 |
| Contribution Margin (Total) | -₹7,14,893.05 | +₹1,36,99,481.55 |
| CM / Order | -₹24.36 | +₹94.88 |

## 4. Four-City Comparison
| Rank | City | Orders | Net GMV | Night CM / Order |
|---|---|---:|---:|---:|
| #1 | Bengaluru | 58,749 | ₹32,123,771.74 | ₹-4.69 |
| #2 | Mumbai | 53,326 | ₹29,164,027.49 | ₹-12.34 |
| #3 | Gurugram | 31,009 | ₹17,017,372.66 | ₹-53.49 |
| #4 | Hyderabad | 30,642 | ₹16,815,852.52 | ₹-54.67 |

## 5. Experiment Findings & Customer Behaviour
- **Free-Delivery Experiment (ITT, 42,000 users):** `+14.85%` order lift (`0.7467` vs `0.6501`, 95% CI `[10.28%, 19.43%]`, Welch *p* = `1.66e-10`), `21.53%` vs `21.18%` buyer conversion (*p* = `0.3773` NS), and `-33.1%` variable CM/user erosion (`₹25.71` vs `₹38.44`).
- **Retention:** `8,968` customers placed ≥1 night order and `7,687` placed ≥2 (`85.72%` repeat rate; mean `3.27` night orders/buyer). `93.8%` of night buyers (`8,408`) also ordered during the day.

## 6. Risks and Limitations
1. Removing free delivery may trim night order frequency by ~13–15%.
2. Only 8 weeks of night history exist (no multi-year seasonal cycle).
3. Night refund rate (`2.72%`) is 1.5× Day (`1.81%`), signaling shift QA risk.
