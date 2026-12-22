-- 06_city_profitability.sql
-- City-level GMV ranking and Night vs Day contribution margin analysis since launch.
-- Includes all night-enabled store-nights (even store-nights with zero orders).

WITH store_nights_by_city AS (
    SELECT
        s.city,
        COUNT(*) AS store_nights,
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
),
city_segment AS (
    SELECT
        o.city,
        o.is_night,
        COUNT(*) AS orders,
        ROUND(SUM(o.gmv), 2) AS gross_gmv,
        ROUND(SUM(o.refund_amount), 2) AS refunded_gmv,
        ROUND(SUM(o.net_gmv), 2) AS net_gmv,
        ROUND(AVG(o.gmv), 2) AS aov,
        ROUND(AVG(CASE WHEN o.is_on_time THEN 1.0 ELSE 0.0 END) * 100, 2) AS on_time_pct,
        ROUND(SUM(o.net_revenue), 2) AS net_revenue,
        ROUND(SUM(o.rider_cost), 2) AS rider_cost,
        ROUND(SUM(o.packaging_cost), 2) AS packaging_cost
    FROM orders_delivered_clean o
    WHERE o.since_launch
    GROUP BY o.city, o.is_night
)
SELECT
    cs.city,
    CASE WHEN cs.is_night THEN 'Night' ELSE 'Day' END AS segment,
    cs.orders,
    cs.gross_gmv,
    cs.refunded_gmv,
    cs.net_gmv,
    cs.aov,
    cs.on_time_pct,
    cs.net_revenue,
    cs.rider_cost,
    cs.packaging_cost,
    CASE WHEN cs.is_night THEN snc.city_night_store_cost ELSE 0.0 END AS night_store_cost,
    ROUND(
        cs.net_revenue - cs.rider_cost - cs.packaging_cost
        - CASE WHEN cs.is_night THEN snc.city_night_store_cost ELSE 0.0 END,
        2
    ) AS contribution_margin,
    ROUND(
        (
            cs.net_revenue - cs.rider_cost - cs.packaging_cost
            - CASE WHEN cs.is_night THEN snc.city_night_store_cost ELSE 0.0 END
        ) / cs.orders,
        2
    ) AS cm_per_order
FROM city_segment cs
INNER JOIN store_nights_by_city snc ON cs.city = snc.city
ORDER BY cs.is_night DESC, cm_per_order ASC;
