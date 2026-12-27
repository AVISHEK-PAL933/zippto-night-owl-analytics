# Zippto Night Owl — Data Dictionary

> Generated in Phase 1 from the actual raw files in `data/raw/extracted/` (no modifications made to raw data).

---

## 1. `orders.csv`
- **Rows:** 340,249 raw rows (336,547 distinct `order_id` values)
- **Columns:** 15
- **Grain (raw):** One order event row per raw ingestion record. Contains duplicate `order_id` records (both exact duplicates and cross-system `app`/`legacy_pos` duplicates), test orders, cancelled orders, and negative refund rows (`-R` suffix).

| Column | Raw Dtype | Nulls | Unique | Key / Role | Meaning & Notes |
| --- | --- | ---: | ---: | --- | --- |
| `order_id` | string | 0 | 336,547 | PK candidate (after dedup) | Unique order identifier (`O0000001`–style, 8 chars). Refund rows append `-R` (10 chars, e.g. `O0306630-R`), referencing the base `DELIVERED` `order_id`. |
| `customer_id` | string | 0 | 40,403 | FK → `customers.customer_id` | Customer identifier (`C######`). `C_TEST_QA` appears on all 917 `is_test=True` rows and is absent from `customers.csv` and `experiment_assignment.csv`. |
| `store_id` | string | 0 | 28 | FK → `stores.store_id` | Fulfilling dark store identifier (`SBEN00`–`SHYD06`). 100% matched to `stores.csv`. |
| `rider_id` | string | 0 | 240 | FK → `riders.rider_id` | Delivery rider identifier (`RBEN000`–`RHYD059`). 100% matched to `riders.csv`. |
| `city` | string | 0 | 13 | Categorical (dirty) | Raw city name with casing, alias, and trailing-whitespace variants (`BLR`, `Bangalore`, `bengaluru `, `Bombay`, `mumbai`, `Gurgaon`, `gurugram`, `Hyd`, `hyderabad `, plus canonical names). |
| `created_at` | string | 0 | 333,070 | Timestamp (mixed TZ) | Order creation timestamp. Mixed formats/timezones by `source_system`: `app` uses naive IST (`YYYY-MM-DD HH:MM:SS`); `legacy_pos` uses UTC (`YYYY-MM-DDTHH:MM:SSZ`). Zero unparseable strings. |
| `source_system` | string | 0 | 2 | Categorical | Source ingestion system: `app` (238,025 rows, IST) or `legacy_pos` (102,224 rows, UTC). |
| `status` | string | 0 | 3 | Categorical | Order status: `DELIVERED` (321,328), `REFUNDED` (10,128), `CANCELLED` (8,793). |
| `gmv` | float64 | 0 | 105,242 | Numeric (INR) | Gross Merchandise Value. Positive for `DELIVERED` and `CANCELLED`; strictly negative for `REFUNDED` rows (min `-3166.67`, max `4088.40`). |
| `discount` | float64 | 0 | 5,120 | Numeric (INR) | Promotional goods discount applied to the order (`0.0` to `75.0`). `0.0` on refund rows. |
| `delivery_fee` | float64 | 0 | 3 | Numeric (INR) | Delivery fee charged: `0.0`, `15.0`, or `25.0`. `0.0` on refund rows. |
| `promo_code` | string | 280,899 (82.56%) | 2 | Categorical (nullable) | Promotional code applied: `SAVE15` (53,726) or `NIGHT15` (5,624); null when no promo applied. |
| `promised_minutes` | int64 | 0 | 2 | Numeric (minutes) | Promised SLA delivery time: `10` (307,854) or `15` (32,395). |
| `delivered_minutes` | float64 | 18,921 (5.56%) | 24 | Numeric (minutes) | Actual delivery duration (`4.0` to `27.0`). Populated for 100% of `DELIVERED` rows (321,328); null for all `REFUNDED` (10,128) and `CANCELLED` (8,793) rows. |
| `is_test` | bool | 0 | 2 | Flag | QA test-order indicator (`True` for 917 rows, all with `customer_id = C_TEST_QA`; `False` for 339,332 rows). |

---

## 2. `customers.csv`
- **Rows:** 42,000 | **Columns:** 3 | **Duplicates:** 0
- **Grain:** One row per registered customer.

| Column | Raw Dtype | Nulls | Unique | Key / Role | Meaning & Notes |
| --- | --- | ---: | ---: | --- | --- |
| `customer_id` | string | 0 | 42,000 | PK | Unique customer identifier. |
| `city` | string | 0 | 4 | Categorical | Canonical home city (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`). |
| `signup_date` | string (date) | 0 | 400 | Date | Customer registration date (`2025-06-30` to `2026-08-03`). |

---

## 3. `stores.csv`
- **Rows:** 28 | **Columns:** 3 | **Duplicates:** 0
- **Grain:** One row per dark store (7 stores per city × 4 cities).

| Column | Raw Dtype | Nulls | Unique | Key / Role | Meaning & Notes |
| --- | --- | ---: | ---: | --- | --- |
| `store_id` | string | 0 | 28 | PK | Unique dark store identifier. |
| `city` | string | 0 | 4 | Categorical | Canonical city (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`). |
| `night_enabled` | bool | 0 | 2 | Flag | Whether the store operates during night hours (00:00–04:00 IST) since launch. 4 stores per city (16 total) are `True`; 3 per city (12 total) are `False`. |

---

## 4. `riders.csv`
- **Rows:** 240 | **Columns:** 2 | **Duplicates:** 0
- **Grain:** One row per delivery rider (60 riders per city × 4 cities).

| Column | Raw Dtype | Nulls | Unique | Key / Role | Meaning & Notes |
| --- | --- | ---: | ---: | --- | --- |
| `rider_id` | string | 0 | 240 | PK | Unique rider identifier. |
| `city` | string | 0 | 4 | Categorical | Canonical city (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`). |

---

## 5. `experiment_assignment.csv`
- **Rows:** 42,000 | **Columns:** 3 | **Duplicates:** 0
- **Grain:** One row per customer (1:1 match with `customers.csv`).

| Column | Raw Dtype | Nulls | Unique | Key / Role | Meaning & Notes |
| --- | --- | ---: | ---: | --- | --- |
| `customer_id` | string | 0 | 42,000 | PK / FK → `customers.customer_id` | Unique customer identifier. 100% overlap with `customers.csv`. |
| `experiment_group` | string | 0 | 2 | Categorical | Randomization arm: `free_delivery` (21,098 users) or `control` (20,902 users). |
| `assigned_at` | string (date) | 0 | 1 | Date | Assignment date (`2026-09-28` for all 42,000 rows). |

---

## 6. `cost_rider_by_hour.csv`
- **Rows:** 24 | **Columns:** 2 | **Duplicates:** 0
- **Grain:** One row per hour of day (0–23 IST).

| Column | Raw Dtype | Nulls | Unique | Key / Role | Meaning & Notes |
| --- | --- | ---: | ---: | --- | --- |
| `hour` | int64 | 0 | 24 | PK | Hour of day (`0` to `23`, IST). |
| `rider_cost_per_order` | float64 | 0 | 3 | Numeric (INR) | Variable rider payout per order: **₹58** (hours 0–3, night), **₹42** (hours 4–5 and 22–23, shoulder), **₹34** (hours 6–21, daytime). |

---

## 7. `cost_sheet.json`
| Key | Value | Unit / Meaning |
| --- | ---: | --- |
| `gross_margin_on_goods` | `0.22` | 22% gross margin on `(GMV - discount)` |
| `packaging_cost_per_order` | `7.0` | ₹7.00 variable packaging cost per order |
| `night_store_cost_per_store_per_night_inr` | `2300.0` | ₹2,300.00 fixed operating cost per night-enabled store per night (00:00–04:00 IST) since launch, spread over that store-night's orders (including zero-order store-nights in total night costs) |
| `notes` | text | *"Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."* |
