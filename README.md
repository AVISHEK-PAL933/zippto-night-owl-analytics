# Zippto Night Owl — End-to-End Data Analytics & Executive Streamlit Dashboard

Production-grade data engineering, SQL/Python unit-economics modeling, randomized experiment inference, demand forecasting, and an interactive **7-section Streamlit BI dashboard** evaluating **Zippto's midnight-to-4 AM ("Night Owl")** 10-minute grocery delivery operation across **Bengaluru, Mumbai, Gurugram, and Hyderabad**.

---

## 1. Project Overview

Zippto launched **00:00–03:59 IST** grocery delivery on **28 September 2026 (Week 9)** across 16 night-enabled dark stores (4 per city) within a 16-week operational dataset (`3 Aug – 22 Nov 2026`, `340,249` raw order rows → `316,981` cleaned delivered orders). Simultaneously, Zippto ran a **42,000-user randomized controlled trial (RCT)** waiving the **₹25 night delivery fee** for half of registered customers (`21,098` `free_delivery` vs `20,902` `control`).

This repository provides a fully reproducible, test-verified (`28/28` Pytest checks passing) analytical pipeline and executive Streamlit application built directly on the verified dataset and cost definitions.

---

## 2. Business Problem & Objectives

Leadership required rigorous, non-fabricated answers to three core strategic questions:
1. **Unit Economics & Store Utilization:** Is midnight-to-4 AM delivery financially sustainable once variable rider/packaging payouts and fixed dark-store operating overhead (`₹2,300/store-night` across all `896` store-nights, including zero-order store-nights) are accounted for?
2. **Customer Habit Formation:** Do night adopters build repeat ordering habits (`85.72%` 2+ repeat rate), and how does their daytime ordering (`04:00–23:59 IST`) compare with non-night customers?
3. **Free-Delivery Experiment ROI & Novelty Decay:** Did waiving the ₹25 night delivery fee lift conversion, order frequency, AOV, or contribution margin—and did the behavioral lift persist across all 8 post-launch weeks?

---

## 3. Key Dashboard Features

- **Zero Hardcoded Metrics:** Every KPI card, Plotly chart, waterfall bridge, and drill-down table computes dynamically from the cleaned datasets and SQLite analytical database via `dashboard/data_service.py`.
- **Global Interactive Sidebar Filters:** Filter dynamically by **Observation Window / Week Range (`Weeks 1–16` or `Since Launch Weeks 9–16`)**, **City (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`)**, **IST Hour Band (all 4 bands covering `00:00–23:59 IST`)**, and **Experiment Group (`free_delivery`, `control`)**.
- **Complete 24-Hour IST Coverage:** Enforces `Night = 00:00–03:59 IST` and `Day = 04:00–23:59 IST` across all 24 hours (explicitly representing `04:00–05:59 Early Day` with `0` delivered orders).
- **Multi-Level Drill-Downs:** City-to-store profitability drill-downs across all 16 night-enabled dark stores, full-RCT vs filtered-slice experiment views, and a read-only **Ask the Data** SQL explorer.

---

## 4. Seven Dashboard Sections (`dashboard/app.py`)

1. **1. Executive Overview:** Post-launch / full-window KPI cards (`173,726` orders since launch, `₹9.51 Cr` Net GMV, `₹558.37` AOV, `₹77.13` CM/order, `85.72%` night repeat rate, `68.90%` on-time SLA) and weekly Night vs Day volume, Net GMV, and contribution-margin trends.
2. **2. Night vs Day Analysis:** Side-by-side operational & margin KPIs (`29,343` Night vs `144,383` Day orders; `80.31%` vs `66.58%` SLA; `2.72%` vs `1.81%` refund rate) plus complete **24-hour (`00..23 IST`)** demand and margin charts/tables.
3. **3. City & Store Performance:** Ranked City Net GMV (`Bengaluru` #1 → `Hyderabad` #4), City Night vs Day CM/order highlighting **Hyderabad (`−₹52.14/night order`)**, and store-level night profitability across all 16 night-enabled stores (`SBEN01` essentially break-even at `+₹0.25/order`).
4. **4. Customer Analytics:** Night repeat rate (`7,687 / 8,968 = 85.72%`), complete categorical frequency distribution (`1..7` and `8+` [`143` users] reconciling exactly to `8,968` active night customers), and observational daytime ordering cohort comparison (`p = 0.9602`).
5. **5. Experiment Analysis:** User-level RCT readout (`5,000`-iteration user-cluster bootstrap, `seed = 42` + Welch *t*-tests), 95% confidence intervals, *p*-values, causal Variable CM impact (`−₹12.48/assigned user`), and weekly novelty-decay visualization separating **Observed Weekly Lift (`+36.57%` LW1 → `−0.03%` LW8)** from the **OLS Fitted Trend (`−4.26 pp/wk, p = 0.0022`)**.
6. **6. Unit Economics (CFO View):** Full P&L waterfall bridge separating **Variable Contribution Margin (`+₹48.71/night order`)** from **Fixed Night Store Overhead (`−₹70.23/night order`, `₹20,60,800` across `896` store-nights)** across all 4 IST hour bands.
7. **7. Forecast & Ask the Data:** Time-based 4-week post-cutoff night demand forecast (`2026-11-23..2026-12-20` anchored at `2026-11-22`; `3.46%` holdout WAPE, `3,538` projected orders/week, `92.9%` empirical 95% PI coverage) plus a safe, predefined read-only SQLite **Ask the Data** explorer.

---

## 5. Technology Stack

- **Core Analytics & Data Engineering:** Python `3.11+`, Pandas, NumPy
- **Database & Analytical SQL:** SQLite (`WAL` mode, indexed tables, CTE scripts)
- **Statistical Inference & Forecasting:** SciPy, vectorized NumPy user-cluster bootstrap (`5,000` resamples), Welch's *t*-test, two-proportion *z*-test, OLS regression
- **Interactive Dashboard & Visualization:** Streamlit, Plotly, Matplotlib
- **Executive PDF Reporting & Testing:** ReportLab, PyMuPDF (`fitz`), Pytest (`streamlit.testing.v1.AppTest`)

---

## 6. Project Structure

```text
zippto-night-owl-analytics/
├── dashboard/
│   ├── __init__.py
│   ├── app.py                            # 7-section interactive Streamlit application
│   └── data_service.py                   # Dynamic filtering & KPI calculation service
├── data/
│   ├── data_dictionary.md                # Verified schema & column definitions
│   ├── raw/extracted/                    # Reference cost/store/rider lookups & questions.md
│   ├── processed/                        # Cleaned dimension lookups (orders/DB generated locally)
│   └── audit/                            # Cleaning audit output directory
├── notebooks/
│   ├── 01_data_exploration.ipynb
│   ├── 02_data_quality_analysis.ipynb
│   ├── 03_business_analysis.ipynb
│   ├── 04_unit_economics.ipynb
│   └── 05_experiment_analysis.ipynb
├── reports/
│   ├── figures/                          # High-DPI analytical charts
│   ├── Zippto_Final_Report.pdf           # 5-page executive report (all 16 sections)
│   ├── CFO_Memo.pdf                      # Strictly 1-page CFO decision memorandum
│   ├── answer_table.md                   # All 12 SQL & Python verified business answers
│   ├── data_quality_report.md            # Before-and-after cleaning & duplicate audit
│   ├── business_analysis_report.md       # Unit economics & store break-even analysis
│   ├── experiment_report.md              # Free-delivery RCT & novelty-decay report
│   ├── forecast_validation_report.md     # 4-week forecast backtest & PI coverage report
│   └── final_validation_report.md        # End-to-end audit & M1–M7 checklist
├── sql/
│   ├── 01_data_quality.sql
│   ├── 02_business_questions.sql         # Executable SQL for all 12 business questions
│   ├── 03_unit_economics.sql             # Daypart, city, 4 hour-band, 24-hour & store margins
│   └── 04_experiment_analysis.sql        # Randomization balance, RCT metrics & weekly novelty
├── src/
│   ├── config.py                         # Paths & fixed business constants
│   ├── data_loader.py                    # Read-only raw dataset loaders
│   ├── data_cleaning.py                  # Phase 2 cleaning & row-level audit pipeline
│   ├── data_validation.py                # 22 automated data-integrity checks
│   ├── database.py                       # SQLite analytical database & store_night_grid builder
│   ├── business_metrics.py               # All 12 SQL vs Python cross-validation checks
│   ├── unit_economics.py                 # Unit economics & refund sensitivity calculations
│   ├── experiment_analysis.py            # 5,000-iteration user-cluster bootstrap RCT engine
│   ├── bonus_analysis.py                 # Daytime cohort analysis, 4-week forecast & Ask-the-Data
│   └── generate_reports_pdf.py           # Automated chart & Unicode PDF report generator
├── tests/
│   ├── test_data_cleaning.py
│   ├── test_business_metrics.py
│   ├── test_unit_economics.py
│   ├── test_experiment_analysis.py
│   ├── test_bonus_analysis.py
│   └── test_dashboard.py                 # Includes 7-page multi-filter Streamlit AppTest suite
├── .gitignore
├── requirements.txt
└── README.md
```

---

## 7. Installation Instructions

```bash
# 1. Clone the repository
git clone https://github.com/AVISHEK-PAL933/zippto-night-owl-analytics.git
cd zippto-night-owl-analytics

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Place the supplied raw CSVs (orders.csv, customers.csv, experiment_assignment.csv)
#    into data/raw/extracted/, then run the reproducible cleaning & SQLite build pipeline:
python -m src.data_cleaning
python -m src.data_validation
python -m src.database
```

---

## 8. How to Run the Streamlit Application & Tests

```bash
# Launch the interactive 7-page Streamlit dashboard (opens at http://localhost:8501)
streamlit run dashboard/app.py

# Optional: Re-verify all 12 SQL vs Python answers and run the 28-test Pytest suite
python -m src.business_metrics
pytest -v
```

---

## 9. Data & Methodology Notes

- **Fixed Business Definitions (`questions.md` & `cost_sheet.json`):**
  - **Night:** `00:00–03:59 IST` (`hour_ist IN (0, 1, 2, 3)`). **Day:** `04:00–23:59 IST` (`hour_ist IN (4..23)`).
  - **Since Launch:** `created_at_ist >= 2026-09-28 00:00:00+05:30` (Weeks 9–16; `56` consecutive nights through `2026-11-22`).
  - **Net Revenue:** `0.22 × (GMV − discount) + delivery_fee` (`22%` retail gross margin on goods net of promotional discounts, plus collected delivery fee).
  - **Operating Costs:** Variable rider payout (`₹58` hours `00–03`, `₹42` hours `04–05` & `22–23`, `₹34` hours `06–21`), packaging (`₹7/order`), and fixed night store cost (`₹2,300/night-enabled store/night` across all `16 × 56 = 896` store-nights = `₹20,60,800`, including zero-order store-nights).
- **Data Cleaning Summary:** From `340,249` raw order rows, the pipeline standardizes `102,359` city variants, converts `102,224` `legacy_pos` UTC timestamps to IST, removes `3,702` duplicate `order_id` rows (`1,133` exact + `2,569` cross-system; `3,685` non-test + `17` test), removes `900` remaining `C_TEST_QA` test orders, separates `8,661` cancelled rows, and links `10,005` negative `-R` refund rows 1:1 to their parent `DELIVERED` order (`316,981` cleaned delivered orders).
- **Dataset Exclusion Policy:** Large raw/processed order & customer CSVs (`35–70 MB`) and the generated `95 MB` SQLite binary (`zippto_night_owl.db`) are intentionally excluded via `.gitignore` to prevent unauthorized redistribution of assessment records and keep repository clone sizes lightweight; lightweight non-customer reference lookups (`cost_sheet.json`, `cost_rider_by_hour.csv`, `stores.csv`, `riders.csv`, `questions.md`) and full regeneration scripts are included.

---

## Visual Analytics Preview

![City Night Profitability & Store Utilization](reports/figures/city_night_profitability.png)

![Experiment Novelty Decay & Weekly Margin](reports/figures/experiment_novelty_and_margin.png)
