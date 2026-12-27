# Phase 5: Free-Delivery Experiment Analysis Report

**Experiment Window:** `2026-09-28 00:00 IST` – `2026-11-22 23:59 IST` (Weeks 9–16 / Launch Weeks 1–8; 56 nights).  
**Unit of Randomization:** `customer_id` (`N = 42,000` assigned users on `2026-09-28`).  
**Bootstrap Configuration:** `5,000` user-level / user-cluster iterations, fixed `seed = 42`.  
**SQL & Python Parity:** Verified across `sql/04_experiment_analysis.sql` and `src/experiment_analysis.py` (`pytest tests/test_experiment_analysis.py` — **3 / 3 PASS**).

---

## 1. Experiment Design & Randomization Validation

All 42,000 registered customers were randomized on launch day (`2026-09-28`) into:
- **Treatment (`free_delivery`):** **21,098 users** (`50.23%`) — ₹25 night delivery fee waived (`delivery_fee = ₹0.00`).
- **Control (`control`):** **20,902 users** (`49.77%`) — standard ₹25 night delivery fee charged (`delivery_fee = ₹25.00`).

| Balance Check | Treatment (`21,098`) | Control (`20,902`) | Test Statistic | P-Value | Assessment |
| --- | ---: | ---: | ---: | ---: | --- |
| Duplicate / Missing Assignments | `0` | `0` | — | — | 100% 1:1 coverage with `customers.csv` |
| Sample Ratio Mismatch (50/50) | `50.23%` | `49.77%` | `χ² = 0.9147` | `0.3389` | **Balanced** (no SRM) |
| City Distribution (4 cities) | Matched | Matched | `χ² = 2.4062` | `0.4925` | **Balanced** across cities |
| Pre-Launch Orders / User (Weeks 1–8) | `3.4076` | `3.4141` | `t = −0.220` | `0.8257` | **Balanced** baseline frequency |
| Pre-Launch GMV / User (Weeks 1–8) | `₹1,961.78` | `₹1,972.91` | `t = −0.622` | `0.5337` | **Balanced** baseline spend |
| Pre-Launch Active Buyer Rate (`>=1` order) | `86.82%` | `85.77%` | `z = +3.14` | `0.0017` | Minor `+1.05 pp` difference in binary incidence, with **zero** difference in mean orders or GMV |

**Randomization Verdict:** Randomization is clean on sample ratio, geography, pre-launch order frequency, and pre-launch GMV. The small `+1.05 pp` incidence difference in pre-launch active share (`86.82%` vs `85.77%`) does not inflate pre-launch orders/user (treatment is slightly *lower* by `-0.0065` orders/user) and is documented transparently as a minor baseline nuance.

---

## 2. Primary Treatment vs Control Results (8-Week Cumulative)

Because fixed night store operating costs (`₹2,060,800` across 896 store-nights) are shared across dark stores serving both arms simultaneously, **Variable Contribution Margin per Assigned User** (`Net Revenue − Rider Cost − Packaging Cost`) measures the true causal financial impact of waiving the ₹25 fee. We also report **Fully-Allocated Contribution Margin** (`allocating ₹70.2314 fixed store cost per night order`) so totals reconcile directly with Phase 4 (`−₹631,513.43`).

| Metric | Statistical Method | Free Delivery (`N=21,098`) | Control (`N=20,902`) | Absolute Effect | Relative Lift | 95% Confidence Interval | P-Value | Significant? |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | --- |
| **Conversion Rate** (`>=1` night order) | Two-proportion z-test | `21.53%` (`4,542`) | `21.18%` (`4,426`) | `+0.35 pp` | `+1.67%` | `[−0.43 pp, +1.14 pp]` | `0.3773` | **No** |
| **Night Orders / Assigned User** | Welch t-test + 5k user bootstrap | `0.7467` (`15,754`) | `0.6501` (`13,589`) | **`+0.0966`** | **`+14.86%`** | **`[+0.0678, +0.1262]`** | `1.66 × 10⁻¹⁰` | **Yes** |
| **Average Order Value (GMV)** | 5k user-cluster ratio bootstrap | `₹475.54` | `₹474.54` | `+₹0.99` | `+0.21%` | `[−₹4.19, +₹6.22]` | `0.7111` | **No** |
| **Variable CM / Night Order** | 5k user-cluster ratio bootstrap | `₹37.26` | `₹61.99` | **`−₹24.73`** | **`−39.89%`** | **`[−₹25.87, −₹23.57]`** | `< 10⁻¹⁵` | **Yes (Negative)** |
| **Variable CM / Assigned User** | Welch t-test + 5k user bootstrap | `₹27.82` | `₹40.30` | **`−₹12.48`** | **`−30.96%`** | **`[−₹14.19, −₹10.80]`** | `5.50 × 10⁻⁴⁸` | **Yes (Negative)** |
| **Fully-Allocated CM / Order** | 5k user-cluster ratio bootstrap | `−₹32.97` | `−₹8.25` | **`−₹24.73`** | — | `[−₹25.87, −₹23.57]` | `< 10⁻¹⁵` | **Yes (Negative)** |
| **Fully-Allocated CM / User** | Welch t-test + 5k user bootstrap | `−₹24.62` | `−₹5.36` | **`−₹19.26`** | — | `[−₹20.35, −₹18.17]` | `< 10⁻²⁰⁰` | **Yes (Negative)** |

---

## 3. Financial Impact Assessment

| Financial Metric (8 Weeks Post-Launch) | Free Delivery Arm | Control Arm | Difference / Impact |
| --- | ---: | ---: | ---: |
| Qualifying Night Orders | `15,754` | `13,589` | `+2,165` orders (`+14.86%` per user) |
| Delivery Fee Charged / Order | `₹0.00` | `₹25.00` | `₹393,850.00` gross fee revenue waived |
| **Total Variable Contribution Margin** | **`+₹586,968.58`** | **`+₹842,317.99`** | **`−₹255,349.41`** (`−₹263,247.90` size-adjusted) |
| **Total Fully-Allocated Contribution Margin** | **`−₹519,456.91`** | **`−₹112,056.52`** | **`82.3%` of total night losses came from free delivery** |
| Projected 8-Week Impact if Rolled Out to All 42k Users | — | — | **`−₹524,050.24`** incremental profit destruction |

**Why More Orders Reduced Profit:** Each control night order earns **+₹61.99** in variable CM (`₹36.99` goods margin net of promos + `₹25.00` delivery fee − `₹65.00` rider & packaging? More precisely: `0.22 × (474.54 − 10.97) + 25 − 58 − 7 = +₹61.99`). Waiving the ₹25 fee slashes variable CM by **40%** to **+₹37.26/order**. To offset a 40% unit-margin cut purely through volume, order frequency would have needed to grow by **`61.99 / 37.26 − 1 = +66.4%`** — more than **4.4×** the actual `+14.86%` lift!

---

## 4. Weekly Novelty Effect Analysis (Launch Weeks 1–8)

| Dataset Week | Launch Week | Treat Orders / User | Ctrl Orders / User | **Frequency Lift (%)** | Freq P-Value | Treat Conv (%) | Ctrl Conv (%) | Treat Var CM / User | Ctrl Var CM / User | **Var CM Diff / User** |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| W9 | **Week 1** | `0.10840` | `0.07937` | **`+36.57%`** | `< 0.0001` | `8.57%` | `6.61%` | `₹3.970` | `₹4.738` | `−₹0.768` |
| W10 | **Week 2** | `0.10034` | `0.07889` | **`+27.19%`** | `< 0.0001` | `8.14%` | `6.75%` | `₹3.836` | `₹5.012` | `−₹1.177` |
| W11 | **Week 3** | `0.09536` | `0.08511` | **`+12.05%`** | `0.0023` | `7.67%` | `7.09%` | `₹3.507` | `₹5.262` | `−₹1.756` |
| W12 | **Week 4** | `0.09044` | `0.07904` | **`+14.42%`** | `0.0004` | `7.48%` | `6.75%` | `₹3.368` | `₹4.867` | `−₹1.499` |
| W13 | **Week 5** | `0.08830` | `0.08014` | **`+10.19%`** | `0.0112` | `7.31%` | `6.78%` | `₹3.314` | `₹4.964` | `−₹1.650` |
| W14 | **Week 6** | `0.09167` | `0.08148` | **`+12.51%`** | `0.0017` | `7.54%` | `6.89%` | `₹3.470` | `₹5.097` | `−₹1.627` |
| W15 | **Week 7** | `0.08797` | `0.08186` | **`+7.47%`** | `0.0620` | `7.19%` | `6.77%` | `₹3.218` | `₹5.049` | `−₹1.831` |
| W16 | **Week 8** | `0.08423` | `0.08425` | **`−0.03%`** | `0.9940` | `6.92%` | `7.17%` | `₹3.139` | `₹5.309` | **`−₹2.170`** |

**Strong Novelty Decay Confirmed:**
- OLS linear trend on weekly frequency lift: **slope = `−4.26 pp / week` (`R² = 0.8145, p = 0.00215`)**.
- Average lift collapsed from **`+31.88%` in Launch Weeks 1–2** to **`+3.72%` in Launch Weeks 7–8** (`−0.03%` in Week 8, completely indistinguishable from zero).
- Notice *why*: **control group demand stayed rock-steady or grew slightly** (`0.0794` → `0.0843` orders/user/week), proving organic night habit formation does **not** require permanent free delivery! Meanwhile, treatment excitement faded back to the exact control baseline while still forfeiting ₹25 on every single order.

---

## 5. Limitations & Business Conclusion

1. **Limitations:** 8-week post-launch horizon precludes >2-month LTV extrapolation; store-level fixed costs (`₹2,300/night`) cannot be randomized at the user level; slight `+1.05 pp` pre-launch active incidence imbalance (though pre-launch order count and GMV are balanced).
2. **Decision:** **Discontinue unconditional free night delivery immediately.** Retaining the standard **₹25 night delivery fee** lifts variable CM per night order from `₹48.71` (blended) to **`₹61.99` (control rate)** — reducing the break-even threshold from **47.2 orders/store-night down to just 37.1 orders/store-night**, which **immediately turns BOTH Bengaluru (`44.96` orders/store-night) and Mumbai (`40.06` orders/store-night) solidly profitable at night!**
