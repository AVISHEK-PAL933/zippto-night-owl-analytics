-- Zippto Night Owl: Phase 5 Free-Delivery Experiment Analysis (SQLite)
-- Unit of randomization: customer_id (experiment_assignment, N = 42,000)
-- Qualifying orders: cleaned, non-test, DELIVERED night orders since launch (2026-09-28 IST)
-- Note: Orders are pre-aggregated by customer_id before LEFT JOIN to experiment_assignment
--       to guarantee index-free linear O(N) joins and prevent NULL-row constant inflation.

-- ============================================================================
-- 1. Randomization Balance: City Distribution by Arm
-- ============================================================================
SELECT
    e.experiment_group,
    c.city,
    COUNT(*) AS assigned_users,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY e.experiment_group), 4) AS pct_within_arm
FROM experiment_assignment e
INNER JOIN customers c ON e.customer_id = c.customer_id
GROUP BY e.experiment_group, c.city
ORDER BY c.city, e.experiment_group;

-- ============================================================================
-- 2. Pre-Launch Baseline Balance (Weeks 1-8, before 2026-09-28 IST)
-- ============================================================================
WITH cust_pre AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS pre_orders,
        SUM(gmv) AS pre_gmv
    FROM orders_delivered
    WHERE since_launch = 0
    GROUP BY customer_id
),
pre_user AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(p.pre_orders, 0) AS pre_orders,
        COALESCE(p.pre_gmv, 0.0) AS pre_gmv
    FROM experiment_assignment e
    LEFT JOIN cust_pre p ON e.customer_id = p.customer_id
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(CASE WHEN pre_orders > 0 THEN 1 ELSE 0 END) AS pre_active_users,
    ROUND(100.0 * SUM(CASE WHEN pre_orders > 0 THEN 1 ELSE 0 END) / COUNT(*), 4) AS pre_active_pct,
    ROUND(AVG(pre_orders), 6) AS pre_orders_per_user,
    ROUND(AVG(pre_gmv), 2) AS pre_gmv_per_user
FROM pre_user
GROUP BY experiment_group
ORDER BY experiment_group;

-- ============================================================================
-- 3. Primary Experiment Metrics (Since Launch, Night Orders)
--    Reports conversion, frequency, AOV, delivery fee, Variable CM (causal
--    incremental profit before shared fixed store cost), and Fully-Allocated CM
--    (allocating fixed ₹2,060,800 night store cost uniformly per night order).
-- ============================================================================
WITH night_store_alloc AS (
    SELECT
        (SELECT SUM(store_night_cost) FROM store_night_grid)
        / CAST((SELECT COUNT(DISTINCT order_id) FROM orders_delivered WHERE since_launch = 1 AND is_night = 1) AS REAL)
        AS store_cost_per_night_order
),
cust_night AS (
    SELECT
        o.customer_id,
        COUNT(DISTINCT o.order_id) AS night_orders,
        SUM(o.gmv) AS night_gmv,
        SUM(o.discount) AS night_discount,
        SUM(o.delivery_fee) AS night_delivery_fee,
        SUM(o.refunded_gmv) AS night_refunded_gmv,
        SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(r.rider_cost_per_order) AS rider_cost,
        SUM(p.packaging_cost_per_order) AS packaging_cost
    FROM orders_delivered o
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1
      AND o.is_night = 1
    GROUP BY o.customer_id
),
user_night AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(cn.night_orders, 0) AS night_orders,
        COALESCE(cn.night_gmv, 0.0) AS night_gmv,
        COALESCE(cn.night_discount, 0.0) AS night_discount,
        COALESCE(cn.night_delivery_fee, 0.0) AS night_delivery_fee,
        COALESCE(cn.night_refunded_gmv, 0.0) AS night_refunded_gmv,
        COALESCE(cn.net_revenue, 0.0) AS net_revenue,
        COALESCE(cn.rider_cost, 0.0) AS rider_cost,
        COALESCE(cn.packaging_cost, 0.0) AS packaging_cost,
        COALESCE(cn.night_orders, 0) * sa.store_cost_per_night_order AS allocated_store_cost
    FROM experiment_assignment e
    LEFT JOIN cust_night cn ON e.customer_id = cn.customer_id
    CROSS JOIN night_store_alloc sa
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS converted_users,
    ROUND(100.0 * SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) / COUNT(*), 4) AS conversion_rate_pct,
    SUM(night_orders) AS total_night_orders,
    ROUND(1.0 * SUM(night_orders) / COUNT(*), 6) AS night_orders_per_user,
    ROUND(SUM(night_gmv) / NULLIF(SUM(night_orders), 0), 2) AS aov_gmv,
    ROUND(SUM(night_delivery_fee) / NULLIF(SUM(night_orders), 0), 2) AS avg_delivery_fee,
    ROUND(SUM(net_revenue) / NULLIF(SUM(night_orders), 0), 2) AS net_rev_per_order,
    ROUND(SUM(net_revenue - rider_cost - packaging_cost), 2) AS total_var_cm,
    ROUND(SUM(net_revenue - rider_cost - packaging_cost) / NULLIF(SUM(night_orders), 0), 2) AS var_cm_per_order,
    ROUND(SUM(net_revenue - rider_cost - packaging_cost) / COUNT(*), 4) AS var_cm_per_assigned_user,
    ROUND(SUM(net_revenue - rider_cost - packaging_cost - allocated_store_cost), 2) AS total_full_cm,
    ROUND(SUM(net_revenue - rider_cost - packaging_cost - allocated_store_cost) / NULLIF(SUM(night_orders), 0), 2) AS full_cm_per_order,
    ROUND(SUM(net_revenue - rider_cost - packaging_cost - allocated_store_cost) / COUNT(*), 4) AS full_cm_per_assigned_user
FROM user_night
GROUP BY experiment_group
ORDER BY experiment_group;

-- ============================================================================
-- 4. Weekly Novelty Effect Analysis (Weeks 9-16 = Launch Weeks 1-8)
-- ============================================================================
WITH arm_sizes AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
weekly_orders AS (
    SELECT
        o.week_num,
        (o.week_num - 8) AS launch_week,
        e.experiment_group,
        COUNT(DISTINCT o.customer_id) AS converted_users,
        COUNT(DISTINCT o.order_id) AS night_orders,
        SUM(o.gmv) AS night_gmv,
        SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(r.rider_cost_per_order) AS rider_cost,
        SUM(p.packaging_cost_per_order) AS packaging_cost
    FROM orders_delivered o
    INNER JOIN experiment_assignment e ON o.customer_id = e.customer_id
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1 AND o.is_night = 1
    GROUP BY o.week_num, e.experiment_group
)
SELECT
    w.week_num,
    w.launch_week,
    w.experiment_group,
    a.assigned_users,
    w.converted_users,
    ROUND(100.0 * w.converted_users / a.assigned_users, 4) AS weekly_conversion_pct,
    w.night_orders,
    ROUND(1.0 * w.night_orders / a.assigned_users, 6) AS orders_per_user,
    ROUND(w.night_gmv / w.night_orders, 2) AS aov_gmv,
    ROUND((w.net_revenue - w.rider_cost - w.packaging_cost) / w.night_orders, 2) AS var_cm_per_order,
    ROUND((w.net_revenue - w.rider_cost - w.packaging_cost) / a.assigned_users, 4) AS var_cm_per_user
FROM weekly_orders w
INNER JOIN arm_sizes a ON w.experiment_group = a.experiment_group
ORDER BY w.week_num, w.experiment_group;
