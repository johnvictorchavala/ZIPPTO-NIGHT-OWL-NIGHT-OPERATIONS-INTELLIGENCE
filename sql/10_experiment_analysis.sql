-- 10_experiment_analysis.sql
-- Randomized free-delivery experiment analysis using all 42,000 assigned users as the denominator (ITT).

WITH user_night_orders AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COUNT(o.order_id) AS night_orders,
        COALESCE(SUM(o.gmv), 0.0) AS night_gmv,
        COALESCE(SUM(o.net_revenue), 0.0) AS night_net_revenue,
        COALESCE(SUM(o.rider_cost + o.packaging_cost), 0.0) AS night_variable_cost
    FROM raw_experiment_assignment e
    LEFT JOIN orders_delivered_clean o
        ON e.customer_id = o.customer_id
        AND o.since_launch = TRUE
        AND o.is_night = TRUE
    GROUP BY e.customer_id, e.experiment_group
),
group_summary AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS ordering_users,
        SUM(night_orders) AS total_night_orders,
        ROUND(AVG(night_orders), 6) AS night_orders_per_assigned_user,
        ROUND(STDDEV_SAMP(night_orders), 6) AS stddev_orders_per_user,
        ROUND(SUM(night_net_revenue - night_variable_cost) / NULLIF(SUM(night_orders), 0), 2) AS var_cm_per_night_order,
        ROUND(AVG(night_net_revenue - night_variable_cost), 2) AS var_cm_per_assigned_user
    FROM user_night_orders
    GROUP BY experiment_group
)
SELECT
    g.*,
    ROUND(
        (
            g.night_orders_per_assigned_user -
            MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_assigned_user END) OVER ()
        ) * 100.0 /
        MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_assigned_user END) OVER (),
        4
    ) AS lift_vs_control_pct
FROM group_summary g
ORDER BY experiment_group DESC;
