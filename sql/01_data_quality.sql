-- Zippto Night Owl: Phase 2/3 Data Quality & Audit Queries (SQLite)
-- Covers Q10 (duplicate rows removed) and Q11 (raw UTC timestamp rows) plus sanity checks.

-- Audit summary breakdown
SELECT
    issue_category,
    action,
    row_count
FROM audit_summary
ORDER BY issue_category, action;

-- Q10: Exact number of duplicate raw order rows removed during cleaning
SELECT
    SUM(row_count) AS duplicate_rows_removed_total,
    SUM(CASE WHEN issue_category = 'duplicate_order_exact' THEN row_count ELSE 0 END) AS exact_duplicates_removed,
    SUM(CASE WHEN issue_category = 'duplicate_order_cross_system' THEN row_count ELSE 0 END) AS cross_system_duplicates_removed
FROM audit_summary
WHERE issue_category IN ('duplicate_order_exact', 'duplicate_order_cross_system');

-- Q11: Exact number of raw rows with timestamps stamped in UTC (source_system = 'legacy_pos')
SELECT
    row_count AS raw_utc_timestamp_rows
FROM audit_summary
WHERE issue_category = 'utc_timestamp_conversion';

-- Integrity Check: Verify no duplicate order_ids remain in orders_delivered
SELECT
    COUNT(*) AS total_rows,
    COUNT(DISTINCT order_id) AS distinct_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_count
FROM orders_delivered;

-- Integrity Check: Verify only the 4 canonical cities remain
SELECT city, COUNT(*) AS delivered_orders
FROM orders_delivered
GROUP BY city
ORDER BY delivered_orders DESC;

-- Integrity Check: Verify zero night orders before launch date (2026-09-28 IST)
SELECT COUNT(*) AS pre_launch_night_orders
FROM orders_delivered
WHERE since_launch = 0 AND is_night = 1;
