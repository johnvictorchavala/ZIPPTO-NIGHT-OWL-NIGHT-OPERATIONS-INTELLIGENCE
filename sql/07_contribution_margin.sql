-- 07_contribution_margin.sql
-- Full unit-economics P&L waterfall since launch, explicitly modeling store-nights with zero orders.

WITH calendar_nights AS (
    SELECT CAST(range AS DATE) AS night_date
    FROM range(
        DATE '2026-09-28',
        (SELECT MAX(order_date) FROM orders_delivered_clean WHERE since_launch) + INTERVAL '1 day',
        INTERVAL '1 day'
    )
),
night_store_grid AS (
    SELECT
        s.store_id,
        s.city,
        c.night_date,
        cs.night_store_cost_per_store_per_night_inr AS store_night_cost
    FROM raw_stores s
    CROSS JOIN calendar_nights c
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = TRUE
),
store_night_orders AS (
    SELECT
        store_id,
        order_date AS night_date,
        COUNT(*) AS night_orders
    FROM orders_delivered_clean
    WHERE since_launch AND is_night
    GROUP BY store_id, order_date
),
store_night_audit AS (
    SELECT
        g.store_id,
        g.city,
        g.night_date,
        COALESCE(o.night_orders, 0) AS night_orders,
        g.store_night_cost
    FROM night_store_grid g
    LEFT JOIN store_night_orders o
        ON g.store_id = o.store_id AND g.night_date = o.night_date
)
SELECT
    COUNT(*) AS total_night_enabled_store_nights,
    SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
    SUM(night_orders) AS total_night_orders,
    ROUND(AVG(night_orders), 2) AS avg_orders_per_store_night,
    ROUND(SUM(store_night_cost), 2) AS total_night_store_cost,
    ROUND(SUM(store_night_cost) / SUM(night_orders), 2) AS night_store_cost_per_order
FROM store_night_audit;
