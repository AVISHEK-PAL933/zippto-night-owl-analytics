# Phase 1: Dataset Profiling & Inspection Report

**Status:** Read-only inspection complete. No raw data was modified or cleaned in this phase.

---

## 1. File Inventory

The dataset files were already present in extracted form at the workspace root (`c:\Users\AVISHEK\OneDrive\Desktop\Accio_job\`). All 9 files were copied unchanged into `zippto-night-owl-analytics/data/raw/extracted/` with verified matching SHA-256 checksums.

| File | Size (bytes) | Rows | Columns | Format / Role |
| --- | ---: | ---: | ---: | --- |
| `orders.csv` | 36,922,116 | 340,249 | 15 | Fact table — raw order events over 16 weeks |
| `customers.csv` | 1,172,579 | 42,000 | 3 | Dimension — customer master |
| `experiment_assignment.csv` | 1,260,629 | 42,000 | 3 | Dimension — A/B experiment arm per customer |
| `riders.csv` | 4,094 | 240 | 2 | Dimension — rider master |
| `stores.csv` | 628 | 28 | 3 | Dimension — dark store master |
| `cost_rider_by_hour.csv` | 208 | 24 | 2 | Cost lookup — variable rider cost by IST hour |
| `cost_sheet.json` | 324 | — | 4 keys | Cost parameters — margin, packaging, night store cost |
| `questions.md` | 1,811 | — | — | Exact definitions and 12 business questions |
| `README.md` | 810 | — | — | Dataset release notes (v1.1) |

---

## 2. The 12 Business Questions & Exact Definitions (`questions.md`)

- **Night:** orders placed between **00:00 and 04:00 IST**. Everything else is **day**.
- **Since launch:** orders placed on or after **28 September 2026, 00:00 IST** (night delivery launched in week 9).
- **Cleaned population:** delivered orders only, duplicates, test orders and city spellings fixed, timestamps in IST. Refunds are separate negative rows linked by `order_id`.
- **Costs:** from `cost_sheet.json` and `cost_rider_by_hour.csv`.

1. How many **delivered orders** are there after cleaning (all 16 weeks)?
2. What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities.
3. What **share of orders** since launch are night orders (%)?
4. What is the **average order value** (GMV) of night orders and of day orders since launch?
5. What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch?
6. What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?
7. Which **city** has the most negative contribution margin per night order?
8. What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more?
9. What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch?
10. How many **duplicate order rows** did you remove?
11. How many **raw rows** have timestamps stamped in UTC?
12. Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift?

---

## 3. Verified Relationships & Referential Integrity

| Relationship | Uniqueness | Unmatched Records | Status |
| --- | --- | ---: | --- |
| `orders.customer_id` → `customers.customer_id` | Many-to-1 | 917 rows | All 917 unmatched rows are `is_test = True` (`customer_id = C_TEST_QA`). **0** real customers unmatched. |
| `orders.store_id` → `stores.store_id` | Many-to-1 | 0 | 100% matched (28 stores). |
| `orders.rider_id` → `riders.rider_id` | Many-to-1 | 0 | 100% matched (240 riders). |
| `orders.customer_id` → `experiment_assignment.customer_id` | Many-to-1 | 917 rows | Same 917 `C_TEST_QA` test rows. **0** real customers unmatched. |
| `customers.customer_id` ↔ `experiment_assignment.customer_id` | 1-to-1 | 0 / 0 | Exact 42,000-user match. |
| `REFUNDED` rows → `DELIVERED` rows | 1-to-1 (after `-R` strip + dedup) | 0 | All 10,128 raw `REFUNDED` rows carry a `-R` suffix (`O#######-R`) and 100% match an existing `DELIVERED` `order_id`. |

---

## 4. Cost Sheet Interpretation

- **Net Revenue Formula** (`cost_sheet.json`):
  `Net revenue = 0.22 × (GMV - discount) + delivery_fee`
- **Packaging Cost (variable):** ₹7.00 per order.
- **Rider Cost (variable, by IST hour):**
  - Hours `0–3` (Night): **₹58.00 / order**
  - Hours `4–5`, `22–23` (Shoulder): **₹42.00 / order**
  - Hours `6–21` (Day): **₹34.00 / order**
- **Night Store Operating Cost (fixed per store-night):**
  - **₹2,300.00 / night-enabled store / night** (00:00–04:00 IST) since launch (2026-09-28).
  - Applies to **16 night-enabled stores** (4 each in Bengaluru, Mumbai, Gurugram, Hyderabad) across every operating night since launch, **including store-nights with zero orders**.

---

## 5. Initial Data-Quality Observations (to resolve in Phase 2)

1. **Duplicate Order Rows (two types!):**
   - Exact duplicate rows (`df.duplicated()`): **1,133** (1,053 `DELIVERED`, 42 `REFUNDED`, 38 `CANCELLED`).
   - Duplicate `order_id` rows beyond unique `order_id`: **3,702** (7,404 rows involved: `3,477 DELIVERED+DELIVERED`, `123 REFUNDED+REFUNDED`, `102 CANCELLED+CANCELLED`).
   - **Key finding:** 2,569 duplicate pairs are *not* exact row duplicates because one copy came from `app` (IST) and/or has a different city spelling variant, while the other came from `legacy_pos` (UTC) — representing the exact same instant (5h 30m offset). Naive `drop_duplicates()` would miss 2,569 duplicates!
2. **City Spelling / Whitespace Inconsistencies:**
   - 13 distinct raw values map to 4 canonical cities:
     - `Bengaluru` (80,300), `bengaluru ` (11,624, trailing space), `Bangalore` (11,578), `BLR` (11,501)
     - `Mumbai` (72,839), `Bombay` (15,687), `mumbai` (15,577)
     - `Gurugram` (42,640), `Gurgaon` (9,228), `gurugram` (9,088)
     - `Hyderabad` (42,111), `hyderabad ` (9,041, trailing space), `Hyd` (9,035)
3. **Mixed UTC & IST Timestamps:**
   - `source_system == 'legacy_pos'`: **102,224 raw rows** — 100% formatted as `YYYY-MM-DDTHH:MM:SSZ` (UTC). Range: `2026-08-03 00:30:34 UTC` to `2026-11-22 23:33:47 UTC` (= `2026-08-03 06:00:34 IST` to `2026-11-23 05:03:47 IST`).
   - `source_system == 'app'`: **238,025 raw rows** — 100% formatted as `YYYY-MM-DD HH:MM:SS` (naive IST). Range: `2026-08-03 06:00:31 IST` to `2026-11-23 04:33:26 IST`.
4. **Refunds as Separate Negative Rows:**
   - 10,128 raw rows (10,005 unique `order_id`s) have `status = REFUNDED`, negative `gmv` (`-3166.67` to `-44.91`), `discount = 0`, `delivery_fee = 0`, `delivered_minutes = NaN`, and a `-R` suffix on `order_id`. All 100% match a `DELIVERED` order after stripping `-R`.
5. **Test Orders:**
   - 917 raw rows have `is_test = True` (886 `DELIVERED`, 31 `CANCELLED`, 0 `REFUNDED`). All 917 have `customer_id = C_TEST_QA`.
6. **Cancelled Orders:**
   - 8,793 raw rows (8,691 unique `order_id`s, including 31 `is_test = True`) have `status = CANCELLED` and `delivered_minutes = NaN`. Must be excluded from delivered-order metrics.
7. **Other Checks:**
   - Zero null values in `order_id`, `customer_id`, `store_id`, `rider_id`, `city`, `created_at`, `source_system`, `status`, `gmv`, `discount`, `delivery_fee`, `promised_minutes`, `is_test`.
   - `delivered_minutes` is null only on `REFUNDED` (10,128) and `CANCELLED` (8,793) — 100% populated on `DELIVERED` (range: 4 to 27 min).
   - `experiment_assignment.csv` has 42,000 unique users: `free_delivery` = 21,098 (50.23%), `control` = 20,902 (49.77%), all assigned on `2026-09-28`.
   - **No missing costs or unparseable timestamps** observed.

---

## 6. Readiness for Phase 2

All 9 files are profiled, relationships verified, and all planted data-quality issues identified with exact counts. Ready for user approval to proceed to **Phase 2: Data Quality and Cleaning**.
