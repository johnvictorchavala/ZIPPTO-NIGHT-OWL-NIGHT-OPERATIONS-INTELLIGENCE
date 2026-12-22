-- 04_timezone_normalization.sql
-- Audits UTC vs IST timestamps in raw data and validates IST conversion boundaries.

-- 1. Count raw rows stamped in UTC vs IST
SELECT
    source_system,
    SUM(CASE WHEN RIGHT(created_at, 1) = 'Z' THEN 1 ELSE 0 END) AS utc_rows,
    SUM(CASE WHEN RIGHT(created_at, 1) <> 'Z' THEN 1 ELSE 0 END) AS ist_rows,
    COUNT(*) AS total_raw_rows
FROM raw_orders
GROUP BY source_system;

-- 2. Verify IST window boundaries before and after launch (2026-09-28 00:00 IST)
SELECT
    since_launch,
    is_night,
    COUNT(*) AS delivered_orders,
    MIN(created_at_ist) AS min_ist,
    MAX(created_at_ist) AS max_ist
FROM orders_delivered_clean
GROUP BY since_launch, is_night
ORDER BY since_launch, is_night;

-- 3. Hourly order distribution in IST (confirms zero orders at 04:00-05:59 IST)
SELECT
    order_hour,
    SUM(CASE WHEN NOT since_launch THEN 1 ELSE 0 END) AS pre_launch_orders,
    SUM(CASE WHEN since_launch THEN 1 ELSE 0 END) AS since_launch_orders
FROM orders_delivered_clean
GROUP BY order_hour
ORDER BY order_hour;
