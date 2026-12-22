-- 01_data_profiling.sql
-- Profiles raw tables: row counts, column nulls, categorical distributions, and data quality anomalies.
-- Expects raw views/tables: raw_orders, raw_customers, raw_stores, raw_riders, raw_experiment_assignment, cost_rider_by_hour, cost_sheet.

-- 1. Raw table row counts
SELECT 'raw_orders' AS table_name, COUNT(*) AS row_count FROM raw_orders
UNION ALL
SELECT 'raw_customers', COUNT(*) FROM raw_customers
UNION ALL
SELECT 'raw_stores', COUNT(*) FROM raw_stores
UNION ALL
SELECT 'raw_riders', COUNT(*) FROM raw_riders
UNION ALL
SELECT 'raw_experiment_assignment', COUNT(*) FROM raw_experiment_assignment
UNION ALL
SELECT 'cost_rider_by_hour', COUNT(*) FROM cost_rider_by_hour;

-- 2. Null & distinct profiling on raw_orders
SELECT
    COUNT(*) AS total_rows,
    COUNT(DISTINCT order_id) AS distinct_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_id_rows,
    SUM(CASE WHEN promo_code IS NULL OR TRIM(promo_code) = '' THEN 1 ELSE 0 END) AS null_promo_code,
    SUM(CASE WHEN delivered_minutes IS NULL THEN 1 ELSE 0 END) AS null_delivered_minutes,
    SUM(CASE WHEN LOWER(CAST(is_test AS VARCHAR)) = 'true' THEN 1 ELSE 0 END) AS test_order_rows,
    SUM(CASE WHEN RIGHT(created_at, 1) = 'Z' THEN 1 ELSE 0 END) AS utc_timestamp_rows
FROM raw_orders;

-- 3. Status distribution
SELECT
    status,
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    ROUND(MIN(CAST(gmv AS DOUBLE)), 2) AS min_gmv,
    ROUND(MAX(CAST(gmv AS DOUBLE)), 2) AS max_gmv
FROM raw_orders
GROUP BY status
ORDER BY raw_rows DESC;

-- 4. Raw city spelling variants
SELECT
    city AS raw_city,
    COUNT(*) AS row_count
FROM raw_orders
GROUP BY city
ORDER BY row_count DESC;

-- 5. Source system & timestamp format audit
SELECT
    source_system,
    COUNT(*) AS row_count,
    SUM(CASE WHEN RIGHT(created_at, 1) = 'Z' THEN 1 ELSE 0 END) AS ends_with_z,
    SUM(CASE WHEN CONTAINS(created_at, 'T') THEN 1 ELSE 0 END) AS has_iso_t
FROM raw_orders
GROUP BY source_system;
