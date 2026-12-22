-- 02_data_cleaning.sql
-- Creates canonical cleaned tables:
--   1. orders_normalized: IST timestamps + standardized city names
--   2. orders_deduped: deduplicated by order_id (3,702 duplicate rows removed)
--   3. orders_clean_all: non-test unique records (all statuses: DELIVERED, REFUNDED, CANCELLED)
--   4. orders_delivered_clean: cleaned DELIVERED orders enriched with linked refund_gmv, rider_cost, packaging_cost, night flags

CREATE OR REPLACE TABLE orders_normalized AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS raw_city,
    CASE LOWER(TRIM(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'bombay' THEN 'Mumbai'
        WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd' THEN 'Hyderabad'
        ELSE TRIM(city)
    END AS city,
    created_at AS raw_created_at,
    source_system,
    (RIGHT(created_at, 1) = 'Z') AS is_utc_raw,
    CASE
        WHEN RIGHT(created_at, 1) = 'Z'
            THEN strptime(LEFT(created_at, 19), '%Y-%m-%dT%H:%M:%S') + INTERVAL '330 minutes'
        ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S')
    END AS created_at_ist,
    status,
    CAST(gmv AS DOUBLE) AS gmv,
    CAST(discount AS DOUBLE) AS discount,
    CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    NULLIF(TRIM(promo_code), '') AS promo_code,
    CAST(promised_minutes AS INTEGER) AS promised_minutes,
    CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    CAST(is_test AS BOOLEAN) AS is_test
FROM raw_orders;

CREATE OR REPLACE TABLE orders_deduped AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, raw_created_at
        ) AS rn
    FROM orders_normalized
) t
WHERE rn = 1;

CREATE OR REPLACE TABLE orders_clean_all AS
SELECT *
FROM orders_deduped
WHERE is_test = FALSE;

CREATE OR REPLACE TABLE refunds_by_order AS
SELECT
    REPLACE(order_id, '-R', '') AS base_order_id,
    SUM(gmv) AS refund_gmv,
    COUNT(*) AS refund_row_count
FROM orders_clean_all
WHERE status = 'REFUNDED'
GROUP BY REPLACE(order_id, '-R', '');

CREATE OR REPLACE TABLE orders_delivered_clean AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.created_at_ist,
    CAST(o.created_at_ist AS DATE) AS order_date,
    EXTRACT(HOUR FROM o.created_at_ist) AS order_hour,
    (EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3) AS is_night,
    (o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    ABS(COALESCE(r.refund_gmv, 0.0)) AS refund_amount,
    (o.gmv + COALESCE(r.refund_gmv, 0.0)) AS net_gmv,
    (r.refund_gmv IS NOT NULL) AS is_refunded,
    rc.rider_cost_per_order AS rider_cost,
    cs.packaging_cost_per_order AS packaging_cost,
    (
        cs.gross_margin_on_goods * ((o.gmv + COALESCE(r.refund_gmv, 0.0)) - o.discount)
        + o.delivery_fee
    ) AS net_revenue,
    s.night_enabled,
    e.experiment_group
FROM orders_clean_all o
LEFT JOIN refunds_by_order r
    ON o.order_id = r.base_order_id
LEFT JOIN cost_rider_by_hour rc
    ON EXTRACT(HOUR FROM o.created_at_ist) = rc.hour
CROSS JOIN cost_sheet cs
LEFT JOIN raw_stores s
    ON o.store_id = s.store_id
LEFT JOIN raw_experiment_assignment e
    ON o.customer_id = e.customer_id
WHERE o.status = 'DELIVERED';
