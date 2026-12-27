-- Zippto Night Owl: The 12 Business Questions (SQLite)
-- Definitions (from questions.md):
--   Night        = 00:00 <= IST hour < 04:00 (is_night = 1). Day = all other hours (is_night = 0).
--   Since launch = created_at_ist >= 2026-09-28 00:00:00 IST (since_launch = 1).
--   Population   = cleaned, non-test, DELIVERED orders (orders_delivered table).
--   Net revenue  = 0.22 * (gmv - discount) + delivery_fee  [from cost_sheet.json].
--   Night store  = 2,300 INR / night-enabled store / night since launch (incl. 0-order store-nights).

-- ============================================================================
-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
-- ============================================================================
SELECT
    COUNT(DISTINCT order_id) AS cleaned_delivered_orders
FROM orders_delivered;

-- ============================================================================
-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked highest to lowest
-- ============================================================================
WITH city_gmv AS (
    SELECT
        city,
        COUNT(DISTINCT order_id) AS delivered_orders,
        ROUND(SUM(gmv), 2) AS gross_gmv,
        ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
        ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv
    FROM orders_delivered
    WHERE since_launch = 1
    GROUP BY city
)
SELECT
    RANK() OVER (ORDER BY net_gmv DESC) AS city_rank,
    city,
    delivered_orders,
    gross_gmv,
    refunded_gmv,
    net_gmv
FROM city_gmv
ORDER BY city_rank;

-- ============================================================================
-- Q3: Night-order share (%) since launch
-- ============================================================================
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(DISTINCT order_id) AS total_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(DISTINCT order_id), 4) AS night_share_pct
FROM orders_delivered
WHERE since_launch = 1;

-- ============================================================================
-- Q4: Average order value (GMV) for night and day orders since launch
-- ============================================================================
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(DISTINCT order_id) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- ============================================================================
-- Q5: On-time delivery % (delivered_minutes <= promised_minutes) since launch
-- ============================================================================
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(DISTINCT order_id) AS delivered_orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(DISTINCT order_id), 4) AS on_time_pct
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- ============================================================================
-- Q6: Contribution margin per order for night and day since launch
--     CM = Net Revenue After Discounts - Rider Cost - Packaging - Night Store Cost
--     Note: Includes ALL night-enabled store-nights since launch, including 0-order nights.
-- ============================================================================
WITH order_economics AS (
    SELECT
        o.order_id,
        o.is_night,
        (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        r.rider_cost_per_order AS rider_cost,
        p.packaging_cost_per_order AS packaging_cost
    FROM orders_delivered o
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1
),
store_night_total AS (
    SELECT
        1 AS is_night,
        SUM(store_night_cost) AS total_night_store_cost,
        COUNT(*) AS total_store_nights,
        SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM store_night_grid
)
SELECT
    CASE WHEN oe.is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(DISTINCT oe.order_id) AS delivered_orders,
    ROUND(SUM(oe.net_revenue), 2) AS total_net_revenue,
    ROUND(SUM(oe.rider_cost), 2) AS total_rider_cost,
    ROUND(SUM(oe.packaging_cost), 2) AS total_packaging_cost,
    ROUND(COALESCE(sn.total_night_store_cost, 0.0), 2) AS total_night_store_cost,
    ROUND(
        SUM(oe.net_revenue) - SUM(oe.rider_cost) - SUM(oe.packaging_cost) - COALESCE(sn.total_night_store_cost, 0.0),
        2
    ) AS total_contribution_margin,
    ROUND(
        (SUM(oe.net_revenue) - SUM(oe.rider_cost) - SUM(oe.packaging_cost) - COALESCE(sn.total_night_store_cost, 0.0))
        / COUNT(DISTINCT oe.order_id),
        2
    ) AS contribution_margin_per_order
FROM order_economics oe
LEFT JOIN store_night_total sn ON oe.is_night = sn.is_night
GROUP BY oe.is_night
ORDER BY oe.is_night DESC;

-- ============================================================================
-- Q7: City with the most negative contribution margin per night order
-- ============================================================================
WITH night_city_orders AS (
    SELECT
        o.city,
        COUNT(DISTINCT o.order_id) AS night_orders,
        SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(r.rider_cost_per_order) AS rider_cost,
        SUM(p.packaging_cost_per_order) AS packaging_cost
    FROM orders_delivered o
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1 AND o.is_night = 1
    GROUP BY o.city
),
night_city_store_cost AS (
    SELECT
        city,
        SUM(store_night_cost) AS night_store_cost,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM store_night_grid
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    sc.store_nights,
    sc.zero_order_store_nights,
    ROUND(o.net_revenue, 2) AS total_net_revenue,
    ROUND(o.rider_cost, 2) AS total_rider_cost,
    ROUND(o.packaging_cost, 2) AS total_packaging_cost,
    ROUND(sc.night_store_cost, 2) AS total_night_store_cost,
    ROUND(o.net_revenue - o.rider_cost - o.packaging_cost - sc.night_store_cost, 2) AS total_cm,
    ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - sc.night_store_cost) / o.night_orders, 2) AS cm_per_night_order
FROM night_city_orders o
INNER JOIN night_city_store_cost sc ON o.city = sc.city
ORDER BY cm_per_night_order ASC;

-- ============================================================================
-- Q8: Night repeat rate (customers with >=2 night orders / >=1 night order * 100)
-- ============================================================================
WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS night_order_count
    FROM orders_delivered
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS customers_with_1plus_night_orders,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS customers_with_2plus_night_orders,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate_pct
FROM customer_night_orders;

-- ============================================================================
-- Q9: Refund rate (refunded GMV as % of GMV) for night and day since launch
--     Refunds attributed to parent DELIVERED order (no double-counting).
-- ============================================================================
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(DISTINCT order_id) AS delivered_orders,
    SUM(CASE WHEN is_refunded = 1 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refunded_gmv) / SUM(gmv), 4) AS refund_rate_pct
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;

-- ============================================================================
-- Q10: Duplicate order rows removed during cleaning (from audit_summary)
-- ============================================================================
SELECT
    SUM(row_count) AS duplicate_rows_removed
FROM audit_summary
WHERE issue_category IN ('duplicate_order_exact', 'duplicate_order_cross_system');

-- ============================================================================
-- Q11: Raw rows with timestamps stamped in UTC (from audit_summary)
-- ============================================================================
SELECT
    row_count AS raw_utc_timestamp_rows
FROM audit_summary
WHERE issue_category = 'utc_timestamp_conversion';

-- ============================================================================
-- Q12: Free-delivery experiment — night orders per assigned user & % lift
--      Pre-aggregates night orders by customer_id first to avoid SQLite choosing
--      idx_deliv_launch_night over idx_deliv_cust (42,000 x 29,343 nested loop).
-- ============================================================================
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS night_orders
    FROM orders_delivered
    WHERE since_launch = 1
      AND is_night = 1
    GROUP BY customer_id
),
user_night_orders AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(cn.night_orders, 0) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN cust_night cn
        ON e.customer_id = cn.customer_id
),
arm_stats AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        CAST(SUM(night_orders) AS REAL) / COUNT(*) AS night_orders_per_user
    FROM user_night_orders
    GROUP BY experiment_group
)
SELECT
    t.assigned_users AS free_delivery_users,
    t.total_night_orders AS free_delivery_night_orders,
    ROUND(t.night_orders_per_user, 6) AS free_delivery_orders_per_user,
    c.assigned_users AS control_users,
    c.total_night_orders AS control_night_orders,
    ROUND(c.night_orders_per_user, 6) AS control_orders_per_user,
    ROUND(t.night_orders_per_user - c.night_orders_per_user, 6) AS abs_diff_orders_per_user,
    ROUND(100.0 * (t.night_orders_per_user - c.night_orders_per_user) / c.night_orders_per_user, 4) AS pct_lift
FROM arm_stats t
CROSS JOIN arm_stats c
WHERE t.experiment_group = 'free_delivery'
  AND c.experiment_group = 'control';
