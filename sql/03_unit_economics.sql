-- Zippto Night Owl: Phase 4 Unit Economics & Contribution Margin (SQLite)
-- Primary formula (cost_sheet.json):
--   Net Revenue = 0.22 * (gmv - discount) + delivery_fee
--   Contribution Margin = Net Revenue - Rider Cost - Packaging Cost - Night Store Cost
--   Night Store Cost = 2,300 INR / night-enabled store / night since launch (incl. 0-order nights)

-- ============================================================================
-- 1. Night vs Day Unit Economics (Since Launch) + Refund Sensitivities
-- ============================================================================
WITH order_ue AS (
    SELECT
        o.order_id,
        o.is_night,
        o.gmv,
        o.discount,
        o.delivery_fee,
        o.refunded_gmv,
        (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        r.rider_cost_per_order AS rider_cost,
        p.packaging_cost_per_order AS packaging_cost,
        p.gross_margin_on_goods AS gm_rate
    FROM orders_delivered o
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1
),
store_night_tot AS (
    SELECT
        1 AS is_night,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
        SUM(store_night_cost) AS night_store_cost
    FROM store_night_grid
)
SELECT
    CASE WHEN u.is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(DISTINCT u.order_id) AS orders,
    ROUND(SUM(u.gmv), 2) AS gross_gmv,
    ROUND(SUM(u.discount), 2) AS total_discount,
    ROUND(SUM(u.delivery_fee), 2) AS total_delivery_fee,
    ROUND(SUM(u.refunded_gmv), 2) AS total_refunded_gmv,
    ROUND(SUM(u.net_revenue), 2) AS total_net_revenue,
    ROUND(SUM(u.rider_cost), 2) AS total_rider_cost,
    ROUND(SUM(u.packaging_cost), 2) AS total_packaging_cost,
    ROUND(COALESCE(sn.night_store_cost, 0.0), 2) AS total_night_store_cost,
    COALESCE(sn.store_nights, 0) AS store_nights,
    COALESCE(sn.zero_order_store_nights, 0) AS zero_order_store_nights,
    ROUND(SUM(u.net_revenue) - SUM(u.rider_cost) - SUM(u.packaging_cost) - COALESCE(sn.night_store_cost, 0.0), 2) AS total_cm,
    ROUND((SUM(u.net_revenue) - SUM(u.rider_cost) - SUM(u.packaging_cost) - COALESCE(sn.night_store_cost, 0.0)) / COUNT(DISTINCT u.order_id), 2) AS cm_per_order,
    ROUND((SUM(u.rider_cost) + SUM(u.packaging_cost) + COALESCE(sn.night_store_cost, 0.0)) / COUNT(DISTINCT u.order_id), 2) AS avg_cost_per_order,
    ROUND((SUM(u.net_revenue) - SUM(u.gm_rate * u.refunded_gmv) - SUM(u.rider_cost) - SUM(u.packaging_cost) - COALESCE(sn.night_store_cost, 0.0)) / COUNT(DISTINCT u.order_id), 2) AS cm_per_order_after_margin_refund,
    ROUND((SUM(u.net_revenue) - SUM(u.refunded_gmv) - SUM(u.rider_cost) - SUM(u.packaging_cost) - COALESCE(sn.night_store_cost, 0.0)) / COUNT(DISTINCT u.order_id), 2) AS cm_per_order_after_full_refund
FROM order_ue u
LEFT JOIN store_night_tot sn ON u.is_night = sn.is_night
GROUP BY u.is_night
ORDER BY u.is_night DESC;

-- ============================================================================
-- 2. City x Daypart Contribution Margin (Since Launch)
-- ============================================================================
WITH city_orders AS (
    SELECT
        o.city,
        o.is_night,
        COUNT(DISTINCT o.order_id) AS orders,
        SUM(o.gmv) AS gross_gmv,
        SUM(o.discount) AS total_discount,
        SUM(o.delivery_fee) AS total_delivery_fee,
        SUM(o.refunded_gmv) AS total_refunded_gmv,
        SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(r.rider_cost_per_order) AS rider_cost,
        SUM(p.packaging_cost_per_order) AS packaging_cost
    FROM orders_delivered o
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1
    GROUP BY o.city, o.is_night
),
city_sn AS (
    SELECT
        city,
        1 AS is_night,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
        SUM(store_night_cost) AS night_store_cost
    FROM store_night_grid
    GROUP BY city
)
SELECT
    c.city,
    CASE WHEN c.is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    c.orders,
    ROUND(c.gross_gmv / c.orders, 2) AS aov_gmv,
    ROUND(c.net_revenue / c.orders, 2) AS net_rev_per_order,
    ROUND(c.rider_cost / c.orders, 2) AS rider_cost_per_order,
    ROUND(c.packaging_cost / c.orders, 2) AS packaging_per_order,
    ROUND(COALESCE(sn.night_store_cost, 0.0) / c.orders, 2) AS store_cost_per_order,
    ROUND(COALESCE(sn.night_store_cost, 0.0), 2) AS total_night_store_cost,
    ROUND(c.net_revenue - c.rider_cost - c.packaging_cost - COALESCE(sn.night_store_cost, 0.0), 2) AS total_cm,
    ROUND((c.net_revenue - c.rider_cost - c.packaging_cost - COALESCE(sn.night_store_cost, 0.0)) / c.orders, 2) AS cm_per_order
FROM city_orders c
LEFT JOIN city_sn sn ON c.city = sn.city AND c.is_night = sn.is_night
ORDER BY c.is_night DESC, cm_per_order ASC;

-- ============================================================================
-- 3. Hour-Band Contribution Margin (Since Launch, All 4 Hour Bands Covering 00:00-23:59 IST)
--    Explicitly includes 04:00-05:59 Early Day (0 orders) so all 24 hours are accounted for.
-- ============================================================================
WITH all_bands AS (
    SELECT 1 AS band_order, '00:00-03:59 Night' AS hour_band, 1 AS is_night, 58.0 AS default_rider_cost
    UNION ALL SELECT 2, '04:00-05:59 Early Day', 0, 42.0
    UNION ALL SELECT 3, '06:00-21:59 Core Day', 0, 34.0
    UNION ALL SELECT 4, '22:00-23:59 Late Shoulder', 0, 42.0
),
banded AS (
    SELECT
        o.order_id,
        CASE
            WHEN o.hour_ist BETWEEN 0 AND 3 THEN 1
            WHEN o.hour_ist BETWEEN 4 AND 5 THEN 2
            WHEN o.hour_ist BETWEEN 6 AND 21 THEN 3
            ELSE 4
        END AS band_order,
        o.gmv,
        (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        r.rider_cost_per_order AS rider_cost,
        p.packaging_cost_per_order AS packaging_cost
    FROM orders_delivered o
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1
),
sn_tot AS (
    SELECT SUM(store_night_cost) AS night_store_cost FROM store_night_grid
)
SELECT
    ab.hour_band,
    COUNT(DISTINCT b.order_id) AS orders,
    ROUND(COALESCE(AVG(b.gmv), 0.0), 2) AS aov_gmv,
    ROUND(COALESCE(AVG(b.net_revenue), 0.0), 2) AS net_rev_per_order,
    ROUND(COALESCE(AVG(b.rider_cost), ab.default_rider_cost), 2) AS rider_cost_per_order,
    ROUND(CASE WHEN COUNT(b.order_id) > 0 THEN AVG(b.packaging_cost) ELSE 0.0 END, 2) AS packaging_per_order,
    ROUND(CASE WHEN ab.is_night = 1 THEN (SELECT night_store_cost FROM sn_tot) ELSE 0.0 END, 2) AS total_night_store_cost,
    ROUND(
        COALESCE(SUM(b.net_revenue), 0.0) - COALESCE(SUM(b.rider_cost), 0.0) - COALESCE(SUM(b.packaging_cost), 0.0)
        - CASE WHEN ab.is_night = 1 THEN (SELECT night_store_cost FROM sn_tot) ELSE 0.0 END,
        2
    ) AS total_cm,
    ROUND(
        CASE WHEN COUNT(DISTINCT b.order_id) > 0 THEN
            (COALESCE(SUM(b.net_revenue), 0.0) - COALESCE(SUM(b.rider_cost), 0.0) - COALESCE(SUM(b.packaging_cost), 0.0)
             - CASE WHEN ab.is_night = 1 THEN (SELECT night_store_cost FROM sn_tot) ELSE 0.0 END)
            / COUNT(DISTINCT b.order_id)
        ELSE 0.0 END,
        2
    ) AS cm_per_order
FROM all_bands ab
LEFT JOIN banded b ON ab.band_order = b.band_order
GROUP BY ab.hour_band, ab.band_order, ab.is_night, ab.default_rider_cost
ORDER BY ab.band_order;

-- ============================================================================
-- 4. Hourly Contribution Margin (All 24 Hours 0..23 IST, Since Launch)
--    Driven from cost_rider_by_hour (0..23) so hours 04 and 05 (Day, 0 orders)
--    are explicitly represented rather than omitted.
-- ============================================================================
WITH hourly AS (
    SELECT
        o.hour_ist,
        COUNT(DISTINCT o.order_id) AS orders,
        AVG(o.gmv) AS aov_gmv,
        SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(r.rider_cost_per_order) AS rider_cost,
        SUM(p.packaging_cost_per_order) AS packaging_cost
    FROM orders_delivered o
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1
    GROUP BY o.hour_ist
),
night_totals AS (
    SELECT
        (SELECT SUM(store_night_cost) FROM store_night_grid) AS total_night_store_cost,
        (SELECT COUNT(DISTINCT order_id) FROM orders_delivered WHERE since_launch = 1 AND is_night = 1) AS total_night_orders
)
SELECT
    r.hour AS hour_ist,
    CASE WHEN r.hour BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS daypart,
    COALESCE(h.orders, 0) AS orders,
    ROUND(COALESCE(h.aov_gmv, 0.0), 2) AS aov_gmv,
    ROUND(CASE WHEN COALESCE(h.orders, 0) > 0 THEN h.net_revenue / h.orders ELSE 0.0 END, 2) AS net_rev_per_order,
    ROUND(r.rider_cost_per_order, 2) AS rider_cost_per_order,
    ROUND(CASE WHEN COALESCE(h.orders, 0) > 0 THEN h.packaging_cost / h.orders ELSE 0.0 END, 2) AS packaging_per_order,
    ROUND(
        CASE WHEN r.hour BETWEEN 0 AND 3 AND COALESCE(h.orders, 0) > 0
             THEN (nt.total_night_store_cost * h.orders / nt.total_night_orders)
             ELSE 0.0 END,
        2
    ) AS allocated_store_cost,
    ROUND(
        CASE WHEN COALESCE(h.orders, 0) > 0 THEN
            (h.net_revenue - h.rider_cost - h.packaging_cost
             - CASE WHEN r.hour BETWEEN 0 AND 3 THEN (nt.total_night_store_cost * h.orders / nt.total_night_orders) ELSE 0.0 END)
            / h.orders
        ELSE 0.0 END,
        2
    ) AS cm_per_order
FROM cost_rider_by_hour r
LEFT JOIN hourly h ON r.hour = h.hour_ist
CROSS JOIN night_totals nt
ORDER BY r.hour;

-- ============================================================================
-- 5. Store-Level Night Profitability (All 16 Night-Enabled Stores, Since Launch)
-- ============================================================================
WITH store_night_orders AS (
    SELECT
        o.store_id,
        o.city,
        COUNT(DISTINCT o.order_id) AS night_orders,
        SUM(o.gmv) AS gross_gmv,
        SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(r.rider_cost_per_order) AS rider_cost,
        SUM(p.packaging_cost_per_order) AS packaging_cost
    FROM orders_delivered o
    INNER JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
    CROSS JOIN cost_params p
    WHERE o.since_launch = 1 AND o.is_night = 1
    GROUP BY o.store_id, o.city
),
store_night_fixed AS (
    SELECT
        store_id,
        city,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
        SUM(store_night_cost) AS night_store_cost
    FROM store_night_grid
    GROUP BY store_id, city
)
SELECT
    f.store_id,
    f.city,
    f.store_nights,
    f.zero_order_store_nights,
    COALESCE(o.night_orders, 0) AS night_orders,
    ROUND(1.0 * COALESCE(o.night_orders, 0) / f.store_nights, 2) AS avg_orders_per_night,
    ROUND(COALESCE(o.net_revenue, 0.0), 2) AS total_net_revenue,
    ROUND(COALESCE(o.rider_cost, 0.0), 2) AS total_rider_cost,
    ROUND(COALESCE(o.packaging_cost, 0.0), 2) AS total_packaging_cost,
    ROUND(f.night_store_cost, 2) AS total_night_store_cost,
    ROUND(COALESCE(o.net_revenue, 0.0) - COALESCE(o.rider_cost, 0.0) - COALESCE(o.packaging_cost, 0.0) - f.night_store_cost, 2) AS total_cm,
    ROUND(
        CASE WHEN COALESCE(o.night_orders, 0) > 0
             THEN (o.net_revenue - o.rider_cost - o.packaging_cost - f.night_store_cost) / o.night_orders
             ELSE NULL END,
        2
    ) AS cm_per_night_order
FROM store_night_fixed f
LEFT JOIN store_night_orders o ON f.store_id = o.store_id
ORDER BY cm_per_night_order ASC;
