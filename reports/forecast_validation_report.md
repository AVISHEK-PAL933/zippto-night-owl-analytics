# Four-Week Night Demand Forecast Validation Report

**Module:** `src/bonus_analysis.py` (`forecast_night_demand_4_weeks`)  
**Dashboard Page:** Page 7 (`4-Week Night Demand Forecast & Ask the Data`)

---

## 1. Historical Dataset Cutoff & Forecast Horizon

- **Historical Night-Order Series:** `56` consecutive operating nights from launch **`2026-09-28`** through the dataset's final observed date **`2026-11-22`** (Weeks 9–16; `29,343` total cleaned delivered night orders).
- **Why Forecast Dates Run `2026-11-23` to `2026-12-20` (Weeks 17–20):** Because `2026-11-22` is the final observed date in the company-supplied dataset, the 4-week (`28-night`) forecast is anchored immediately after the dataset cutoff (`2026-11-23` through `2026-12-20`). No synthetic observations between `2026-11-23` and the evaluation wall-clock date are fabricated.

---

## 2. Time-Based Train / Holdout Validation Design

All three candidate models were trained and evaluated on identical chronological partitions and identical error definitions:
- **Training Partition (First 42 Nights / Weeks 9–14):** `2026-09-28` to `2026-11-08` (`42` observations).
- **Holdout Validation Partition (Final 14 Nights / Weeks 15–16):** `2026-11-09` to `2026-11-22` (`14` observations).
- **Metrics:**
  - $\text{MAE} = \frac{1}{14}\sum_{t=1}^{14} |y_t - \hat{y}_t|$
  - $\text{WAPE (\%)} = \frac{\sum_{t=1}^{14} |y_t - \hat{y}_t|}{\sum_{t=1}^{14} y_t} \times 100$

| Rank | Candidate Model | Holdout MAE (Orders / Night) | Holdout WAPE (%) | Selection Verdict |
| ---: | --- | ---: | ---: | --- |
| **1** | **Flat 7-Day Moving Average (Trailing Steady-State)** | **17.54** | **3.46%** | **Selected** — adapts to post-novelty steady state |
| 2 | Day-of-Week Seasonal Mean (Full 42-Day Baseline) | 23.40 | 4.61% | Biased upward by Weeks 9–10 free-delivery novelty spike |
| 3 | Linear Trend + Day-of-Week OLS (Alternative) | 23.60 | 4.65% | Over-extrapolates early novelty decay slope after stabilization |

---

## 3. Why Trailing 7-Day Moving Average Outperformed Full-Window Models

1. **Regime stabilization after novelty decay:** In Weeks 9–10, the free-delivery experiment created a temporary novelty surge (`~565` orders/night), whereas by Weeks 14–16 treatment lift decayed to zero and aggregate night demand stabilized around `~505` orders/night. Full-window seasonal means overweight the early surge, while linear OLS trend keeps projecting downward past the organic floor.
2. **Minimal weekday vs weekend divergence across the 00:00–03:59 IST window:** Historical day-of-week means span a narrow band (`509.5` on Thursday to `538.5` on Wednesday; Saturday `520.8`, Sunday `526.1`), so trailing level accuracy dominates day-of-week seasonality.

---

## 4. Prediction Interval Methodology, Empirical Coverage & 4-Week Projection

- **95% Prediction Interval Methodology:** Out-of-sample holdout residual Student-*t* interval (`df = 13, t_{0.975, 13} = 2.160`, holdout residual `SD = 22.37` orders/night → `±48.3` orders/night around point forecast).
- **Empirical Holdout Coverage:** **`92.9%` (`13 / 14` holdout nights fell inside the 95% interval)**; 56-night lag-1 autocorrelation is low (`r = 0.173`), supporting constant-width short-horizon intervals over the 4-week steady state.
- **Refitted Post-Cutoff 4-Week Forecast (`2026-11-23` – `2026-12-20`):**
  - Daily point forecast (last 7 observed nights `2026-11-16..2026-11-22` mean = `505.43` orders/night [`3,538 / 7`], 95% PI `[457.10, 553.76]` orders/night).
  - Weekly totals (Weeks 17, 18, 19, 20 — summed from unrounded daily predictions before rounding): **`3,538.00` night orders/week** (`14,152` orders over 4 weeks), compared with `3,667.88/week` under the full-history Day-of-Week baseline and `3,435.72 → 3,281.03/week` under Trend+DoW OLS.
- **Key Limitation:** Forecasts assume the existing pricing/store footprint regime (`50%` free delivery, `16` night stores). Implementing the recommended pricing & hub-consolidation restructuring will shift realized volume and should trigger immediate forecast re-baselining.
