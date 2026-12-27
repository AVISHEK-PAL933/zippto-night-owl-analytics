# Phase 4: Unit Economics & Contribution Margin Report

**Scope:** Cleaned, non-test, `DELIVERED` orders since launch (`2026-09-28 00:00 IST` through `2026-11-22 23:59 IST` — 8 weeks / 56 operating nights). All SQL (`sql/03_unit_economics.sql`) and Python (`src/unit_economics.py`) calculations reconciled across **13 / 13** automated validation checks.

---

## 1. Accounting Methodology & Refund Treatment

Following `cost_sheet.json` verbatim:
- **Gross Merchandise Value (GMV):** Gross order value before discounts and refunds.
- **Discounts:** Goods promotional discounts (`SAVE15`, `NIGHT15`). Waived delivery fees for the `free_delivery` arm appear directly as `delivery_fee = ₹0` (never subtracted twice).
- **Net Revenue After Discounts (Primary):** `0.22 × (GMV − discount) + delivery_fee`
- **Variable Operating Costs:**
  - **Rider cost** (`cost_rider_by_hour.csv`): ₹58/order (00:00–03:59 IST), ₹42/order (22:00–23:59 IST; 04:00–05:59 IST has 0 orders), ₹34/order (06:00–21:59 IST).
  - **Packaging cost:** ₹7.00/order.
- **Fixed Night Store Cost:** ₹2,300 / night-enabled store / night across **all 16 night-enabled stores × 56 post-launch nights = 896 store-nights = ₹2,060,800.00**. Explicitly built via a complete `stores × night_calendar` grid (`store_night_grid`) so zero-order store-nights would be charged automatically (**verified: 0 zero-order store-nights occurred**).
- **Refund Sensitivity (Documented Explicitly):** `cost_sheet.json` does not deduct refunds inside its net-revenue formula, so our **primary** contribution margin matches `cost_sheet.json` and Q6/Q7. Below we also show two sensitivities:
  1. *Margin-on-refund adjustment:* deducting `22% × refunded_gmv` (reversing goods margin on refunded items).
  2. *Full-refund absorption:* deducting `100% × refunded_gmv` (if Zippto absorbs full refunded GMV without supplier recovery).

---

## 2. Revenue & Cost Build-Up: Night vs Day (Since Launch)

| Component | Night (`00:00–03:59 IST`) | Night / Order | Day (`04:00–23:59 IST`) | Day / Order |
| --- | ---: | ---: | ---: | ---: |
| Delivered Orders | **29,343** | — | **144,383** | — |
| Gross GMV | ₹13,940,154.26 | ₹475.08 | ₹83,063,651.18 | ₹575.30 |
| Promo Discounts | ₹318,078.94 | ₹10.84 | ₹1,693,106.82 | ₹11.73 |
| Delivery Fees Collected | ₹339,725.00 | ₹11.58 | ₹2,165,745.00 | ₹15.00 |
| **Net Revenue After Discounts** | **₹3,336,581.57** | **₹113.71** | **₹20,067,264.76** | **₹138.99** |
| − Rider Cost | −₹1,701,894.00 | −₹58.00 | −₹5,026,270.00 | −₹34.81 |
| − Packaging Cost | −₹205,401.00 | −₹7.00 | −₹1,010,681.00 | −₹7.00 |
| **= Variable Contribution Margin** | **+₹1,429,286.57** | **+₹48.71** | **+₹14,030,313.76** | **+₹97.17** |
| − Fixed Night Store Cost (896 store-nights) | −₹2,060,800.00 | −₹70.23 | ₹0.00 | ₹0.00 |
| **= Contribution Margin (Primary)** | **−₹631,513.43** | **−₹21.52** | **+₹14,030,313.76** | **+₹97.17** |
| *Sensitivity 1: Less 22% × Refunded GMV* | *−₹714,893.05* | ***−₹24.36*** | *+₹13,699,481.56* | ***+₹94.88*** |
| *Sensitivity 2: Less 100% × Refunded GMV* | *−₹1,010,511.71* | ***−₹34.44*** | *+₹12,526,531.01* | ***+₹86.76*** |

**Key Takeaway:** Every night order is **variable-margin positive (+₹48.71/order)**, meaning each incremental order helps pay down fixed store overhead. However, fixed night store costs (**₹70.23/order**) exceed variable margin by **₹21.52/order**, making night operations **margin-negative overall (−₹631,513.43 over 8 weeks)** under all three refund interpretations.

---

## 3. City-Level Profitability & Break-Even Analysis

### Night (`00:00–03:59 IST`, 224 store-nights per city = 4 stores × 56 nights)

| City | Night Orders | Orders / Store-Night | Net Rev / Order | Var CM / Order | Store Cost / Order | Total Night CM | **CM / Night Order** | Break-Even Orders / Store-Night |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Hyderabad (Worst)** | 5,061 | 22.59 | ₹114.65 | +₹49.65 | ₹101.80 | −₹263,896.17 | **−₹52.14** | 46.32 |
| **Gurugram** | 5,239 | 23.39 | ₹112.68 | +₹47.68 | ₹98.34 | −₹265,379.95 | **−₹50.65** | 48.23 |
| **Mumbai** | 8,973 | 40.06 | ₹113.01 | +₹48.01 | ₹57.42 | −₹84,421.58 | **−₹9.41** | 47.91 |
| **Bengaluru** | 10,070 | 44.96 | ₹114.39 | +₹49.39 | ₹51.16 | −₹17,815.72 | **−₹1.77** | 46.57 |
| **All Cities** | **29,343** | **32.75** | **₹113.71** | **+₹48.71** | **₹70.23** | **−₹631,513.43** | **−₹21.52** | **47.22** |

### Day (`04:00–23:59 IST`; 0 orders in `04:00–05:59 IST`)

| City | Day Orders | AOV (GMV) | Net Rev / Order | Rider + Pkg / Order | Total Day CM | **CM / Day Order** |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bengaluru | 48,679 | ₹574.42 | ₹138.80 | ₹41.81 | ₹4,721,095.36 | **+₹96.98** |
| Hyderabad | 25,581 | ₹575.15 | ₹138.94 | ₹41.80 | ₹2,484,849.01 | **+₹97.14** |
| Mumbai | 44,353 | ₹575.08 | ₹138.96 | ₹41.82 | ₹4,308,567.26 | **+₹97.14** |
| Gurugram | 25,770 | ₹577.50 | ₹139.44 | ₹41.81 | ₹2,515,802.12 | **+₹97.63** |

**Diagnosis:** Day unit economics are virtually identical across all four cities (~+₹97/order). At night, variable CM per order is also nearly identical (~+₹48–50/order), so **fixed-cost utilization (orders per store-night)** explains almost the entire city profitability gap:
- **Hyderabad (−₹52.14/order)** and **Gurugram (−₹50.65/order)** average ~23 orders/store-night — less than **half** the ~47 orders/store-night needed to break even, generating **83.8%** of total night losses (−₹529K of −₹632K).
- **Bengaluru (−₹1.77/order)** is within **1.6 orders/store-night** of break-even (and one store, **`SBEN01`**, achieved **46.21 orders/night** and sits essentially at break-even at **+₹0.25/order**, +₹636.62 total over 8 weeks).
- **Mumbai (−₹9.41/order)** is ~7.9 orders/store-night short of break-even.

---

## 4. Hour-Band & Hourly Profitability

Note: Following the global definition (`Night = 00:00–03:59 IST`, `Day = 04:00–23:59 IST`), all 4 hour bands across 24 hours are accounted for below; Zippto recorded **0 delivered orders between 04:00 and 05:59 IST**.

| Hour Band | Orders | AOV (GMV) | Net Rev / Order | Rider Cost | Packaging | Night Store Cost | Total CM | **CM / Order** |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `00:00–03:59 Night` | 29,343 | ₹475.08 | ₹113.71 | ₹58.00 | ₹7.00 | ₹2,060,800.00 | −₹631,513.43 | **−₹21.52** |
| `04:00–05:59 Early Day` | 0 | ₹0.00 | ₹0.00 | ₹42.00 (rate) | ₹0.00 | ₹0.00 | ₹0.00 | **₹0.00** |
| `06:00–21:59 Core Day` | 129,727 | ₹575.28 | ₹138.98 | ₹34.00 | ₹7.00 | ₹0.00 | +₹12,710,941.25 | **+₹97.98** |
| `22:00–23:59 Late Shoulder` | 14,656 | ₹575.48 | ₹139.02 | ₹42.00 | ₹7.00 | ₹0.00 | +₹1,319,372.51 | **+₹90.02** |

Within night hours (`00:00–03:59`), demand drops steeply across the night:
- `00:00–00:59`: **12,281** orders (41.9% of night volume)
- `01:00–01:59`: **8,796** orders (30.0%)
- `02:00–02:59`: **5,303** orders (18.1%)
- `03:00–03:59`: **2,963** orders (10.1%)

---

## 5. Is Night Delivery Margin-Positive?

**No — not yet.** Night delivery lost **₹631,513.43 (−₹21.52/order)** over its first 8 weeks (and −₹24.36 to −₹34.44/order under refund adjustments). However, because variable margin is solidly positive (**+₹48.71/order**) and **Bengaluru is already at the threshold of break-even** (`SBEN01` is already profitable), profitability is fundamentally a **store-density / utilization problem** rather than a broken variable-cost model. Final strategic recommendations await **Phase 5 (Experiment & Novelty Analysis)** to determine whether the free-delivery subsidy is helping or hurting unit economics.
