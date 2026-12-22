# Zippto Night Owl — Night Operations Intelligence

> *"Understanding the economics of midnight grocery delivery through data."*

**Live Links (Public — No Login Required):**
- **Interactive BI Dashboard (Vercel):** https://zippto-night-owl-night-operations-i.vercel.app
- **CFO Report & One-Page Memo (PDF):** https://zippto-night-owl-night-operations-i.vercel.app/final_report.pdf
- **Public GitHub Repository:** https://github.com/johnvictorchavala/ZIPPTO-NIGHT-OWL-NIGHT-OPERATIONS-INTELLIGENCE

An enterprise-grade Business Intelligence, SQL Analytics, Dynamic Decision Engine, and Experimentation Platform evaluating whether **Zippto's midnight-to-4:00 AM IST delivery operations** are making or losing money across 16 weeks (`340,249` raw rows / `316,981` cleaned delivered orders) and 4 metro markets.

---

## Executive Findings

- **Dynamic CFO Decision Engine Verdict:** **MODIFY** (Continue high-density markets with fee restoration; consolidate or pause underutilized dark stores in Hyderabad & Gurugram).
- **Unit Economics Since Launch (28 Sep – 22 Nov 2026 IST):** Night orders (`29,343`, **16.89%** share) lose **`-₹24.36/order`** (`-₹7,14,893.05` total) vs Day orders (`144,383`) earning **`+₹94.88/order`** (`+₹1,36,99,481.55` total).
- **City Divergence:** **Hyderabad** is the worst night market (**`-₹54.67/order`**), closely followed by **Gurugram** (**`-₹53.49/order`**), due to ~23 orders/store-night against `₹2,300/store-night` fixed shift costs. Bengaluru (`-₹4.69/order`) and Mumbai (`-₹12.34/order`) approach breakeven.
- **Customer Retention & SLA:** **`85.72%`** of night buyers (`7,687 / 8,968`) reordered 2+ times, and Night achieved **`80.31%`** on-time delivery (+13.73 pp above Day), though Night refund rate is **`2.72%`** vs Day **`1.81%`**.
- **Randomized Free-Delivery Experiment (42,000 Assigned Users, ITT):** Waiving the `₹25` night delivery fee increased orders/user by **`+14.85%`** (`0.7467` vs `0.6501`, 95% CI `[10.28%, 19.43%]`, Welch *p* = `1.66e-10`), failed to expand unique buyer adoption (`+0.35 pp`, *p* = `0.3773`), and cut variable CM/assigned user from `₹38.44` to `₹25.71`.

---

## The 12 Verified Business Questions — Answer Table

*(All metrics computed via DuckDB SQL on cleaned, non-test `DELIVERED` orders in IST; `-R` refunds linked by parent `order_id`; zero-order store-nights included via calendar cross-join; experiment uses all 42,000 assigned users.)*

| Q# | Business Question | Verified Answer | SQL Reference |
|---|---|---|---|
| **Q1** | Delivered orders after cleaning (all 16 weeks) | **`316,981`** | `sql/11_final_12_questions.sql` |
| **Q2** | Net GMV (GMV − refunds) by city since launch, ranked | **#1 Bengaluru** `₹3,21,23,771.74` · **#2 Mumbai** `₹2,91,64,027.49` · **#3 Gurugram** `₹1,70,17,372.66` · **#4 Hyderabad** `₹1,68,15,852.52` | `sql/11_final_12_questions.sql` |
| **Q3** | Share of orders since launch that are night orders (%) | **`16.89%`** (`29,343 / 173,726`) | `sql/05_night_day_analysis.sql` |
| **Q4** | Average order value (GMV) of night and day orders since launch | Night **`₹475.08`** · Day **`₹575.30`** | `sql/11_final_12_questions.sql` |
| **Q5** | On-time % (delivered within promised minutes) since launch | Night **`80.31%`** · Day **`66.58%`** | `sql/11_final_12_questions.sql` |
| **Q6** | Contribution margin per order since launch (incl. zero-order store-nights) | Night **`-₹24.36`** · Day **`+₹94.88`** *(100% cash refund sensitivity: Night `-₹34.44`, Day `+₹86.76`)* | `sql/07_contribution_margin.sql` |
| **Q7** | City with most negative contribution margin per night order | **Hyderabad (`-₹54.67/order`)** *(Gurugram `-₹53.49`, Mumbai `-₹12.34`, Bengaluru `-₹4.69`)* | `sql/06_city_profitability.sql` |
| **Q8** | Night repeat rate (% of night buyers with 2+ night orders since launch) | **`85.72%`** (`7,687 / 8,968`) | `sql/08_customer_retention.sql` |
| **Q9** | Refund rate (refunded GMV as % of GMV) since launch | Night **`2.72%`** · Day **`1.81%`** | `sql/09_refund_analysis.sql` |
| **Q10** | Duplicate order rows removed | **`3,702`** (`1,133` exact + `2,569` cross-system) | `sql/03_duplicate_detection.sql` |
| **Q11** | Raw rows with timestamps in UTC | **`102,224`** (`100%` of `legacy_pos`) | `sql/04_timezone_normalization.sql` |
| **Q12** | Experiment: night orders per assigned user & % lift (ITT) | Free Delivery **`0.746706`** (`15,754 / 21,098`) vs Control **`0.650129`** (`13,589 / 20,902`) · Lift **`+14.85%`** (`95% CI [10.28%, 19.43%]`, *p* = `1.66e-10`) | `sql/10_experiment_analysis.sql` |

---

## Repository Structure

```text
zippto-night-owl/
├── app.py                              # Clean light-first Streamlit entrypoint (18 public views)
├── requirements.txt                    # Dependencies (Streamlit Community Cloud ready)
├── .streamlit/config.toml              # Light default Stripe/Linear-inspired theme
├── data/
│   ├── raw/                            # Immutable raw zip & extracted CSV/JSON files
│   ├── processed/                      # Optimized Parquet tables & analytics_bundle.json
│   └── metadata/                       # Pipeline lineage & validation metadata (run_metadata.json)
├── src/
│   ├── config.py                       # Theme palettes, paths, cost loader
│   ├── data_loader.py                  # DuckDB raw registration & Parquet query helpers
│   ├── data_cleaning.py                # Cleaning SQL orchestration & Parquet export
│   ├── validation.py                   # Automated 9-point data quality & financial scorecard
│   ├── metrics.py                      # Filtered DuckDB queries, masked explorer, sklearn drivers
│   ├── profitability.py                # Hypothetical CFO scenario simulator
│   ├── experiment.py                   # Intent-to-Treat statistical engine (Welch t, MWU, CIs)
│   ├── decision_engine.py              # Dynamic weighted Continue / Modify / Stop engine
│   ├── insight_generator.py            # Automated Finding -> Evidence -> Implication -> Action engine
│   ├── ai_analyst.py                   # Grounded analytical assistant (rule-based + optional LLM)
│   ├── report_generator.py             # ReportLab PDF & CFO memo generator
│   └── etl.py                          # Full reproducible pipeline runner
├── sql/                                # 11 executable DuckDB SQL scripts (01_data_profiling..11_final_12_questions)
├── dashboard/
│   ├── styles/theme.py                 # Clean light/dark CSS & Plotly chart theme
│   ├── components/widgets.py           # Compact metric cards, global filters, PNG/CSV export helpers
│   └── pages/                          # Modular page views (p01..p18 + private p99)
├── reports/
│   ├── cfo_memo.md                     # Full 13-section CFO report & decision memo
│   ├── final_report.pdf                # Formatted ReportLab PDF deliverable
│   ├── data_dictionary.md
│   ├── data_cleaning_methodology.md
│   └── methodology.md
└── tests/                              # Automated pytest validation, decision engine & AppTest suite
```

---

## Setup & Execution

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Run ETL & generate ReportLab PDF report:**
   ```bash
   python -m src.etl
   python -c "from src.etl import build_pipeline; from src.report_generator import generate_pdf_report; generate_pdf_report(build_pipeline(False))"
   ```
3. **Run all automated tests:**
   ```bash
   pytest -v
   ```
4. **Launch dashboard:**
   ```bash
   streamlit run app.py
   ```
