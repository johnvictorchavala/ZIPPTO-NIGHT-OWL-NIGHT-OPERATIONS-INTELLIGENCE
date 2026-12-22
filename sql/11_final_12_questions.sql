-- 11_final_12_questions.sql
-- Produces the authoritative answers to all 12 Zippto Night Owl business questions on cleaned data.

-- Q1: Total delivered orders after cleaning across all 16 weeks
SELECT 1 AS question_no, 'Delivered orders after cleaning (16 weeks)' AS metric,
       CAST(COUNT(*) AS VARCHAR) AS answer
FROM orders_delivered_clean;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
SELECT
    ROW_NUMBER() OVER (ORDER BY SUM(net_gmv) DESC) AS rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount), 2) AS refunds,
    ROUND(SUM(net_gmv), 2) AS net_gmv
FROM orders_delivered_clean
WHERE since_launch
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3: Share of orders since launch that are night orders (%)
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(SUM(CASE WHEN is_night THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 4) AS night_order_share_pct
FROM orders_delivered_clean
WHERE since_launch;

-- Q4: Average order value (GMV) of night and day orders since launch
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv
FROM orders_delivered_clean
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q5: On-time delivery % for night and day orders since launch
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    COUNT(*) AS total_orders,
    ROUND(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100, 2) AS on_time_pct
FROM orders_delivered_clean
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q6: Contribution margin per order for night and day since launch (including zero-order store-nights)
WITH store_nights AS (
    SELECT COUNT(*) * MAX(cs.night_store_cost_per_store_per_night_inr) AS total_night_store_cost
    FROM raw_stores s
    CROSS JOIN (
        SELECT CAST(range AS DATE) AS night_date
        FROM range(
            DATE '2026-09-28',
            (SELECT MAX(order_date) FROM orders_delivered_clean WHERE since_launch) + INTERVAL '1 day',
            INTERVAL '1 day'
        )
    ) d
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = TRUE
)
SELECT
    CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS segment,
    COUNT(*) AS orders,
    ROUND(
        (SUM(o.net_revenue - o.rider_cost - o.packaging_cost)
         - CASE WHEN o.is_night THEN MAX(sn.total_night_store_cost) ELSE 0.0 END) / COUNT(*),
        2
    ) AS contribution_margin_per_order
FROM orders_delivered_clean o
CROSS JOIN store_nights sn
WHERE o.since_launch
GROUP BY o.is_night
ORDER BY o.is_night DESC;

-- Q7: City with the most negative contribution margin per night order
WITH city_store_nights AS (
    SELECT
        s.city,
        COUNT(*) * MAX(cs.night_store_cost_per_store_per_night_inr) AS city_night_store_cost
    FROM raw_stores s
    CROSS JOIN (
        SELECT CAST(range AS DATE) AS night_date
        FROM range(
            DATE '2026-09-28',
            (SELECT MAX(order_date) FROM orders_delivered_clean WHERE since_launch) + INTERVAL '1 day',
            INTERVAL '1 day'
        )
    ) d
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = TRUE
    GROUP BY s.city
)
SELECT
    o.city,
    COUNT(*) AS night_orders,
    ROUND(
        (SUM(o.net_revenue - o.rider_cost - o.packaging_cost) - MAX(csn.city_night_store_cost)) / COUNT(*),
        2
    ) AS night_cm_per_order
FROM orders_delivered_clean o
INNER JOIN city_store_nights csn ON o.city = csn.city
WHERE o.since_launch AND o.is_night
GROUP BY o.city
ORDER BY night_cm_per_order ASC;

-- Q8: Night repeat rate (% of customers with >=1 night order who placed >=2)
WITH cust AS (
    SELECT customer_id, COUNT(*) AS cnt
    FROM orders_delivered_clean
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day since launch
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount) * 100.0 / SUM(gmv), 2) AS refund_rate_pct
FROM orders_delivered_clean
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q10: Number of duplicate order rows removed
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- Q11: Number of raw rows with timestamps in UTC
SELECT
    COUNT(*) AS raw_utc_rows
FROM raw_orders
WHERE RIGHT(created_at, 1) = 'Z';

-- Q12: Experiment: night orders per assigned user & % lift
WITH user_night AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM raw_experiment_assignment e
    LEFT JOIN orders_delivered_clean o
        ON e.customer_id = o.customer_id
        AND o.since_launch = TRUE
        AND o.is_night = TRUE
    GROUP BY e.customer_id, e.experiment_group
),
grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS night_orders,
        AVG(night_orders) AS orders_per_user
    FROM user_night
    GROUP BY experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(orders_per_user, 6) AS night_orders_per_assigned_user,
    ROUND(
        (orders_per_user - MAX(CASE WHEN experiment_group = 'control' THEN orders_per_user END) OVER ()) * 100.0 /
        MAX(CASE WHEN experiment_group = 'control' THEN orders_per_user END) OVER (),
        2
    ) AS lift_pct
FROM grp
ORDER BY experiment_group DESC;
