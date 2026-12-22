-- 08_customer_retention.sql
-- Analyzes night customer retention and repeat frequency since launch (2026-09-28 00:00 IST).

WITH customer_night_orders AS (
    SELECT
        o.customer_id,
        o.city,
        COUNT(*) AS night_order_count,
        SUM(o.gmv) AS total_night_gmv,
        MIN(o.created_at_ist) AS first_night_order,
        MAX(o.created_at_ist) AS last_night_order
    FROM orders_delivered_clean o
    WHERE o.since_launch AND o.is_night
    GROUP BY o.customer_id, o.city
)
SELECT
    COUNT(*) AS customers_with_1plus_night_order,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS customers_with_2plus_night_orders,
    SUM(CASE WHEN night_order_count = 1 THEN 1 ELSE 0 END) AS one_time_night_customers,
    ROUND(
        SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
        4
    ) AS night_repeat_rate_pct,
    ROUND(AVG(night_order_count), 2) AS avg_night_orders_per_night_customer,
    MAX(night_order_count) AS max_night_orders_by_customer
FROM customer_night_orders;

-- Frequency distribution
WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM orders_delivered_clean
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    CASE
        WHEN night_order_count = 1 THEN '1 order'
        WHEN night_order_count = 2 THEN '2 orders'
        WHEN night_order_count BETWEEN 3 AND 5 THEN '3-5 orders'
        WHEN night_order_count BETWEEN 6 AND 10 THEN '6-10 orders'
        ELSE '11+ orders'
    END AS frequency_bucket,
    COUNT(*) AS customer_count,
    SUM(night_order_count) AS total_orders
FROM customer_night_orders
GROUP BY 1
ORDER BY MIN(night_order_count);
