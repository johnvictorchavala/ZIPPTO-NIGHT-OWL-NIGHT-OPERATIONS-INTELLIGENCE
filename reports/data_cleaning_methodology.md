# Data Cleaning Documentation — Zippto Night Owl

## Cleaning Funnel Summary
| Stage | Row Count | Change | Rule / Rationale |
|---|---:|---:|---|
| 1. Raw `orders.csv` | 340,249 | — | Raw export from `app` and `legacy_pos` |
| 2. Normalize Timestamps & Cities | 340,249 | 0 | Shift 102,224 `legacy_pos` UTC (`...Z`) rows `+05:30` to IST; map 13 city strings to 4 canonical cities |
| 3. Deduplicate by `order_id` | 336,547 | -3,702 | Remove 1,133 exact duplicates + 2,569 cross-system `app`/`legacy_pos` duplicates (0 field conflicts after normalization) |
| 4. Remove QA Test Orders | 335,647 | -900 | Exclude `is_test = TRUE` (`customer_id = C_TEST_QA`) |
| 5. Separate `CANCELLED` Orders | 326,986 | -8,661 | Exclude cancelled orders per business rule ("delivered orders only") |
| 6. Link `REFUNDED` (`-R`) Rows | 316,981 | -10,005 | Aggregate `-R` negative GMV rows by `base_order_id` and left-join onto parent `DELIVERED` orders |

## Key Engineering & Audit Findings
1. **Cross-System Timestamp + City Duplicates:** Many duplicate `order_id` rows appear once in `legacy_pos` (UTC `...Z`, e.g., `Bombay`) and once in `app` (IST, e.g., `mumbai`). Naive `SELECT DISTINCT *` only removes 1,133 rows; normalizing timezones and city names first proves all 3,702 excess `order_id` rows are identical duplicates (`0` conflicts).
2. **Refund Timestamp Offset (+6 Hours):** Every single one of the 10,005 `REFUNDED` rows is stamped exactly 6 hours after its parent `DELIVERED` order. Attributing refunds by the refund row's own timestamp misclassifies **4,303 refunds** between Night and Day and **33 refunds** across the 28 Sep launch boundary. Linking via `REPLACE(order_id, '-R', '')` resolves this completely.
3. **Referential Integrity After Cleaning:** 100% of cleaned `DELIVERED` orders match `customers.csv`, `stores.csv`, `riders.csv`, and `experiment_assignment.csv`, with 0 city mismatches across tables.
