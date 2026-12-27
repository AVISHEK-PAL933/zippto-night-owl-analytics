# Phase 2 & Phase 4 Audit: Data Quality & Cleaning Report

**Status:** Verified against raw source files (`data/raw/extracted/orders.csv`) and row-level audit (`data/audit/data_quality_audit.csv`). All **22 / 22** automated integrity checks and UTC-to-IST midnight/launch boundary tests PASS. Raw files remain untouched.

---

## 1. Before-and-After Cleaning Table (All 5 Planted Data-Quality Issues)

| Issue | Rows before | Rows affected | Fix applied | Rows after |
| --- | ---: | ---: | --- | ---: |
| **1. Inconsistent city spellings / whitespace** | 340,249 | **102,359** | Mapped 13 raw variants (incl. trailing spaces `'bengaluru '`, `'hyderabad '` and aliases `BLR`, `Bangalore`, `Bombay`, `Gurgaon`, `Hyd`) to 4 canonical cities (`city_raw` preserved; 0 mismatches vs `stores.csv`). | 340,249 |
| **2. Mixed UTC & IST timestamps** | 340,249 | **102,224** UTC (`legacy_pos`) | Parsed `legacy_pos` ISO `Z` timestamps as UTC and converted to `Asia/Kolkata (+05:30)`; localized `238,025` `app` rows as `Asia/Kolkata (+05:30)` (`created_at_raw` preserved; midnight & `2026-09-28 00:00 IST` launch boundaries verified). | 340,249 |
| **3. Duplicate order rows (`order_id`)** | 340,249 | **3,702** removed (`1,133` exact + `2,569` cross-system/spelling) | Verified 0 business-attribute conflicts across all 3,702 duplicate pairs; deterministically retained `app` (native IST) over `legacy_pos` (UTC). Includes `3,685` non-test + `17` test duplicate rows. | 336,547 |
| **4. Test orders (`is_test=True`, `C_TEST_QA`)** | 336,547 (340,249 raw) | **900** removed after dedup (**917** raw `is_test=True`) | Removed all rows with `is_test=True` / `customer_id='C_TEST_QA'` (`17` duplicate test rows were already removed in Step 3; `0` test rows remain). | 335,647 |
| **5. Negative refund rows (`-R`) & cancelled orders** | 335,647 | **10,005** `REFUNDED` (`10,128` raw) + **8,661** `CANCELLED` (`8,793` raw) | Separated `10,005` negative-GMV `-R` rows into `orders_refunds_clean.csv` and linked 1:1 to parent `DELIVERED` `order_id` (`refunded_gmv`, never counted as delivered orders); separated `8,661` `CANCELLED` rows. | **316,981** (`DELIVERED`) |

---

## 2. Explicit Clarification: `3,702` vs `3,685` Duplicate Rows (Q10 Definition)

Cross-tabulating `data/audit/data_quality_audit.csv` against `is_test` in raw `orders.csv`:

| Duplicate Mechanism | Non-Test (`is_test=False`) | Test (`is_test=True`, `C_TEST_QA`) | Total Removed |
| --- | ---: | ---: | ---: |
| **Exact duplicate rows** (all 15 raw columns identical) | 1,127 | 6 | **1,133** |
| **Cross-system / spelling duplicate `order_id`s** (`app` IST vs `legacy_pos` UTC & city aliases) | 2,558 | 11 | **2,569** |
| **Total duplicate `order_id` rows removed** | **3,685** | **17** | **3,702** |

- **Which count answers Q10 (*"How many duplicate order rows did you remove?"*)?** **3,702** answers Q10 because Q10 (alongside Q11's raw UTC count `102,224`) measures rows removed by deduplication across the raw `orders.csv` table (`340,249 − 336,547 = 3,702`). If test rows (`917` raw) were filtered out prior to deduplication, `3,685` non-test duplicate rows would be removed (`3,702 + 900 = 917 + 3,685 = 4,602` total excluded rows → identical **`316,981`** cleaned delivered orders).

---

## 3. Midnight UTC-to-IST & Launch-Date Boundary Verification

- `2026-09-27T18:29:59Z` (`legacy_pos` UTC) → `2026-09-27 23:59:59+05:30` → `since_launch = False`, `hour_ist = 23`, `is_night = False` (`Day`).
- `2026-09-27T18:30:00Z` (`legacy_pos` UTC) → `2026-09-28 00:00:00+05:30` → `since_launch = True`, `hour_ist = 0`, `is_night = True` (`Night`).
- `2026-09-27T22:29:59Z` (`legacy_pos` UTC) → `2026-09-28 03:59:59+05:30` → `since_launch = True`, `hour_ist = 3`, `is_night = True` (`Night`).
- `2026-09-27T22:30:00Z` (`legacy_pos` UTC) → `2026-09-28 04:00:00+05:30` → `since_launch = True`, `hour_ist = 4`, `is_night = False` (`Day`).
- Verified in cleaned `orders_delivered`: max pre-launch timestamp = `2026-09-27 23:59:27+05:30`; min since-launch timestamp = `2026-09-28 00:00:28+05:30`; `0` pre-launch night orders exist.
