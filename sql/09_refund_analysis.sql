-- 09_refund_analysis.sql
-- Analyzes refund rates and refund value by Night vs Day and by City since launch.
-- Refunds are joined to the original DELIVERED order via base_order_id (stripping '-R').

SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS refunded_order_pct,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(SUM(refund_amount) * 100.0 / SUM(gmv), 4) AS refund_rate_pct
FROM orders_delivered_clean
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- City x Night/Day refund breakdown
SELECT
    city,
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(SUM(refund_amount) * 100.0 / SUM(gmv), 2) AS refund_rate_pct
FROM orders_delivered_clean
WHERE since_launch
GROUP BY city, is_night
ORDER BY city, is_night DESC;
