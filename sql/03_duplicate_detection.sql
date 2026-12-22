-- 03_duplicate_detection.sql
-- Audits duplicate rows in raw_orders: exact vs cross-system duplicates after IST + city normalization.

-- 1. Summary of duplicate order_ids
SELECT
    COUNT(*) AS raw_row_count,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;

-- 2. Duplicate breakdown by status and test flag
WITH ranked AS (
    SELECT
        order_id,
        status,
        CAST(is_test AS BOOLEAN) AS is_test,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY source_system, created_at) AS rn
    FROM raw_orders
)
SELECT
    status,
    is_test,
    COUNT(*) AS duplicate_rows_removed
FROM ranked
WHERE rn > 1
GROUP BY status, is_test
ORDER BY duplicate_rows_removed DESC;

-- 3. Verify whether duplicate order_ids differ on normalized business attributes
WITH dup_ids AS (
    SELECT order_id
    FROM orders_normalized
    GROUP BY order_id
    HAVING COUNT(*) > 1
)
SELECT
    COUNT(*) AS duplicate_order_ids_with_conflicting_fields
FROM (
    SELECT
        n.order_id
    FROM orders_normalized n
    INNER JOIN dup_ids d ON n.order_id = d.order_id
    GROUP BY n.order_id
    HAVING COUNT(DISTINCT (
        customer_id || '|' || store_id || '|' || rider_id || '|' || city || '|' ||
        CAST(created_at_ist AS VARCHAR) || '|' || status || '|' ||
        CAST(gmv AS VARCHAR) || '|' || CAST(discount AS VARCHAR) || '|' ||
        CAST(delivery_fee AS VARCHAR) || '|' || COALESCE(promo_code, '') || '|' ||
        CAST(promised_minutes AS VARCHAR) || '|' || COALESCE(CAST(delivered_minutes AS VARCHAR), '') || '|' ||
        CAST(is_test AS VARCHAR)
    )) > 1
) conflicts;
