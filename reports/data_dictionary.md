# Data Dictionary — Zippto Night Owl

## 1. Raw Source Files (`data/raw/extracted/`)

### `orders.csv` (340,249 raw rows, 15 columns)
| Column | Raw Type | Description | Quality Notes |
|---|---|---|---|
| `order_id` | VARCHAR | Unique order identifier (`O0000001` or `O0000001-R` for refunds) | 3,702 duplicate `order_id` rows across `app` & `legacy_pos` |
| `customer_id` | VARCHAR | Foreign key to `customers.csv` (`C000000`–`C041999`, or `C_TEST_QA`) | 917 raw test rows use `C_TEST_QA` |
| `store_id` | VARCHAR | Foreign key to `stores.csv` (`SBEN00`..`SHYD06`) | 28 unique dark stores |
| `rider_id` | VARCHAR | Foreign key to `riders.csv` (`RBEN000`..`RHYD059`) | 240 unique riders |
| `city` | VARCHAR | City name where order occurred | 13 raw variants (`Bombay`, `BLR`, `Bangalore`, `Gurgaon`, `Hyd`, trailing spaces) |
| `created_at` | VARCHAR | Order or refund timestamp | Mixed TZ: 102,224 UTC (`...Z`, `legacy_pos`) + 238,025 IST (`app`); refund rows are +6h after parent order |
| `source_system` | VARCHAR | Ingestion system (`app` or `legacy_pos`) | `legacy_pos` always UTC; `app` always IST |
| `status` | VARCHAR | `DELIVERED` (321,328), `REFUNDED` (10,128), `CANCELLED` (8,793) | `REFUNDED` rows are negative GMV adjustments linked via `-R` suffix |
| `gmv` | DOUBLE | Gross Merchandise Value in INR (negative on `REFUNDED` rows) | Range: `-3,166.67` to `4,088.40` |
| `discount` | DOUBLE | Promotional discount applied in INR | Range: `0.00` to `75.00` |
| `delivery_fee` | DOUBLE | Customer delivery fee charged in INR | `0.0` (night free-delivery arm), `15.0` (day), `25.0` (night control) |
| `promo_code` | VARCHAR | Promo code (`SAVE15` day, `NIGHT15` night, or NULL) | 280,899 nulls (orders without promo) |
| `promised_minutes` | INTEGER | Promised SLA minutes (`10` day, `15` night) | 0 nulls |
| `delivered_minutes` | DOUBLE | Actual delivery time in minutes | 18,921 nulls (all on `CANCELLED`/`REFUNDED` rows; 0 nulls on `DELIVERED`) |
| `is_test` | BOOLEAN | QA/test order flag (`True` / `False`) | 917 raw rows (`900` unique) flagged `True` |

### `customers.csv` (42,000 rows)
- `customer_id`: Primary key (`C000000`–`C041999`).
- `city`: Canonical customer home city (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`).
- `signup_date`: Customer registration date (`YYYY-MM-DD`).

### `stores.csv` (28 rows)
- `store_id`: Primary key (7 stores per city).
- `city`: Canonical city name.
- `night_enabled`: Boolean (`True` for 16 stores — 4 per city; `False` for 12 stores).

### `riders.csv` (240 rows)
- `rider_id`: Primary key (60 riders per city).
- `city`: Canonical city name.

### `experiment_assignment.csv` (42,000 rows)
- `customer_id`: Foreign key to `customers.csv`.
- `experiment_group`: `free_delivery` (21,098) or `control` (20,902).
- `assigned_at`: Randomization date (`2026-09-28`).

### `cost_sheet.json` & `cost_rider_by_hour.csv`
- `gross_margin_on_goods`: `0.22` (22% gross margin on `(Net GMV - discount)`).
- `packaging_cost_per_order`: `₹7.00` per delivered order.
- `night_store_cost_per_store_per_night_inr`: `₹2,300.00` per night-enabled store per night.
- `cost_rider_by_hour.csv`: `₹58.00` (hours 0–3), `₹42.00` (hours 4–5, 22–23), `₹34.00` (hours 6–21).

---

## 2. Processed Tables (`data/processed/`)
- **`orders_delivered.parquet`** (`316,981` rows): Deduplicated, non-test `DELIVERED` orders with `created_at_ist`, `city`, `is_night`, `since_launch`, `is_on_time`, linked `refund_amount`, `net_gmv`, `rider_cost`, `packaging_cost`, `net_revenue`, and `experiment_group`.
- **`store_nights.parquet`** (`896` rows): Cross-join of 16 `night_enabled` stores × 56 calendar nights (`2026-09-28` to `2026-11-22`), guaranteeing zero-order store-nights are always priced at `₹2,300`.
- **`experiment_users.parquet`** (`42,000` rows): Intent-to-Treat user-level table joining all assigned users to their night order counts and variable contribution margin.
