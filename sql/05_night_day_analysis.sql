-- 05_night_day_analysis.sql
-- Compares Night (00:00-04:00 IST) vs Day (all other hours) since launch (2026-09-28 00:00 IST).

WITH store_nights_calendar AS (
    SELECT
        s.store_id,
        s.city,
        d.night_date
    FROM raw_stores s
    CROSS JOIN (
        SELECT CAST(range AS DATE) AS night_date
        FROM range(
            DATE '2026-09-28',
            (SELECT MAX(order_date) FROM orders_delivered_clean WHERE since_launch) + INTERVAL '1 day',
            INTERVAL '1 day'
        )
    ) d
    WHERE s.night_enabled = TRUE
),
night_fixed_cost AS (
    SELECT
        COUNT(*) AS total_store_nights,
        COUNT(*) * MAX(cs.night_store_cost_per_store_per_night_inr) AS total_night_store_cost
    FROM store_nights_calendar
    CROSS JOIN cost_sheet cs
),
segment_agg AS (
    SELECT
        CASE WHEN is_night THEN 'Night (00:00-04:00 IST)' ELSE 'Day (06:00-23:59 IST)' END AS segment,
        is_night,
        COUNT(*) AS orders,
        ROUND(SUM(gmv), 2) AS gross_gmv,
        ROUND(SUM(refund_amount), 2) AS refunded_gmv,
        ROUND(SUM(net_gmv), 2) AS net_gmv,
        ROUND(AVG(gmv), 2) AS aov_gross,
        ROUND(AVG(net_gmv), 2) AS aov_net,
        ROUND(SUM(refund_amount) / SUM(gmv) * 100, 2) AS refund_rate_pct,
        ROUND(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100, 2) AS on_time_pct,
        ROUND(SUM(discount), 2) AS total_discounts,
        ROUND(SUM(delivery_fee), 2) AS total_delivery_fees,
        ROUND(SUM(net_revenue), 2) AS total_net_revenue,
        ROUND(SUM(rider_cost), 2) AS total_rider_cost,
        ROUND(SUM(packaging_cost), 2) AS total_packaging_cost
    FROM orders_delivered_clean
    WHERE since_launch
    GROUP BY is_night
)
SELECT
    sa.*,
    ROUND(sa.orders * 100.0 / SUM(sa.orders) OVER (), 2) AS order_share_pct,
    CASE WHEN sa.is_night THEN nfc.total_night_store_cost ELSE 0.0 END AS total_night_store_cost,
    ROUND(
        sa.total_net_revenue - sa.total_rider_cost - sa.total_packaging_cost
        - CASE WHEN sa.is_night THEN nfc.total_night_store_cost ELSE 0.0 END,
        2
    ) AS contribution_margin,
    ROUND(
        (
            sa.total_net_revenue - sa.total_rider_cost - sa.total_packaging_cost
            - CASE WHEN sa.is_night THEN nfc.total_night_store_cost ELSE 0.0 END
        ) / sa.orders,
        2
    ) AS contribution_margin_per_order
FROM segment_agg sa
CROSS JOIN night_fixed_cost nfc
ORDER BY sa.is_night DESC;
