# Zippto Night Owl — Final Audit, Correction & Submission Validation Report

**Validation Timestamp:** 2026-12-27 IST  
**Overall Submission Status:** **READY FOR SUBMISSION — ALL MANDATORY (M1–M7), BONUS (A, B, C), AND 7-PAGE DASHBOARD AUDITS VERIFIED**

---

## 1. Dashboard Page → Module → SQL → Source Table Architecture Map

| Dashboard Page | Python Module(s) | Cross-Checked SQL Reference | Source Table(s) / File(s) | Key Audited Metrics |
| --- | --- | --- | --- | --- |
| **Page 1: Executive Overview** | `dashboard/app.py`, `dashboard/data_service.py` | `sql/02_business_questions.sql` (`Q1`–`Q6`, `Q8`, `Q9`) | `orders_delivered_clean.csv`, `stores_clean.csv`, `cost_sheet.json` | `173,726` post-launch orders (`316,981` 16w), Net GMV `₹9.51 Cr`, AOV `₹558.37`, CM `₹77.13/ord`, Repeat `85.72%`, On-time `68.90%` |
| **Page 2: Night vs Day Analysis** | `dashboard/app.py`, `dashboard/data_service.py` | `sql/02_business_questions.sql` (`Q3`–`Q6`, `Q9`), `sql/03_unit_economics.sql` (`#4 Hourly`) | `orders_delivered_clean.csv`, `cost_rider_by_hour_clean.csv`, `store_night_grid` | All **24 IST hours (`00..23`)** incl. `04–05` (`0` delivered orders) in `Day (04:00–23:59 IST)`; Night `29,343` (`16.89%`) vs Day `144,383` (`83.11%`) |
| **Page 3: City & Store Performance** | `dashboard/app.py`, `dashboard/data_service.py` | `sql/02_business_questions.sql` (`Q2`, `Q7`), `sql/03_unit_economics.sql` (`#2`, `#5`) | `orders_delivered_clean.csv`, `stores_clean.csv`, `store_night_grid` | City Net GMV (`₹95,121,024.41`), Hyderabad worst night CM (`−₹52.14/ord`), all 16 night stores (`896` store-nights = `₹20,60,800`, `SBEN01` `~BE +₹0.25`) |
| **Page 4: Customer Analytics** | `dashboard/app.py`, `src/bonus_analysis.py` | `sql/02_business_questions.sql` (`Q8`) | `orders_delivered_clean.csv`, `customers_clean.csv` | `8,968` active night customers (`1,281` 1-order + `7,687` 2+ = `85.72%`); categorical `1..7` + `8+` (`143` users) = `8,968`; observational daytime cohort comparison |
| **Page 5: Experiment Analysis** | `dashboard/app.py`, `src/experiment_analysis.py` | `sql/02_business_questions.sql` (`Q12`), `sql/04_experiment_analysis.sql` (`#1`–`#4`) | `experiment_assignment_clean.csv`, `orders_delivered_clean.csv` | `21,098` Treat vs `20,902` Ctrl; `5,000`-iter user bootstrap (`seed=42`); observed weekly lift (`+36.57%` W1 → `−0.03%` W8) separated from OLS fitted trend (`−4.26 pp/wk`) |
| **Page 6: Unit Economics (CFO)** | `dashboard/app.py`, `dashboard/data_service.py`, `src/unit_economics.py` | `sql/03_unit_economics.sql` (`#1`, `#3`) | `orders_delivered_clean.csv`, `cost_sheet.json`, `store_night_grid` | P&L waterfall (`₹2.09Cr` goods margin + `₹25.05L` fees = `₹2.34Cr` net rev → `₹1.55Cr` var CM − `₹20.61L` fixed store = `₹1.34Cr` net CM); all **4 IST hour bands** |
| **Page 7: Forecast & Ask the Data** | `dashboard/app.py`, `src/bonus_analysis.py` | `PREDEFINED_ASK_QUERIES` (read-only SQLite `mode=ro`) | `zippto_night_owl.db`, `orders_delivered_clean.csv` | 4-week post-cutoff forecast (`2026-11-23..2026-12-20` anchored at `2026-11-22`, `3.46% WAPE`, `92.9%` PI coverage); safe formatted read-only SQL explorer |

---

## 2. Problems Identified & Corrected During Final Audit

| Area | Issue Identified | Correction Applied | Final Status |
| --- | --- | --- | --- |
| **Global Day Definition & Hours 04–05** | Pages 2 & 6 and `03_unit_economics.sql` grouped only active order hours (`22` hours / `3` bands), omitting IST hours `04` and `05` (`0` delivered orders) and labeling Day as `06:00–23:59 IST`. | Enforced `Day = 04:00–23:59 IST` globally; added `04:00-05:59 Early Day` to `ALL_HOUR_BANDS` (4 bands); reindexed Page 2 & SQL `#4` across all **24 hours (`0..23`)** and Page 6 & SQL `#3` across all **4 hour bands**. | **FIXED** |
| **Page 4 Frequency Chart (`143` Missing Customers)** | Plotly Express auto-coerced `["1".."7", "8+"]` to a numeric x-axis and dropped `"8+"` (`92 + 38 + 6 + 7 = 143` users), summing to `8,825` instead of `8,968`. | Enforced `type="category"` with explicit `categoryarray=["1".."7", "8+"]` and added exact bucket reconciliation caption (`8,825 + 143 = 8,968`). | **FIXED** |
| **Page 4 Daytime Cannibalization Wording** | Dashboard caption claimed night delivery *"causes zero cannibalization"* from a self-selected post-launch observational cohort split. | Rewrote Page 4, Final Report, and CFO Memo language to distinguish observed daytime rates (`3.439` vs `3.437`), statistical association (`p = 0.9602`, DiD `p = 0.0889`), and observational limitations. | **FIXED** |
| **Page 5 Week 8 Novelty Chart Visibility** | Week 8's observed `−0.03%` bar was `<0.2 px` tall and colored near-white by `Blues` continuous color scale, making Week 7 (`+7.47%`) appear to be the final bar. | Replaced with high-contrast categorical bar+line figure displaying outside data labels on all 8 weeks (`+7.47%` LW7, `−0.03%` LW8) overlaid with the separately labeled OLS fitted trend (`−4.26 pp/wk`, `+0.14%` at LW8). | **FIXED** |
| **Page 7 Forecast Cutoff & Ask-the-Data** | Forecast needed explicit dataset-cutoff banner (`2026-11-22`); `Ask the Data` displayed unformatted `316981` and fell back to Q1 on unrecognized prompts. | Added historical cutoff callout + Student-*t* `92.9%` empirical PI coverage; added `format_ask_result_df` (`316,981`), expanded catalog to all 12 questions, and added `empty` / `unrecognized` / `db_error` guards. | **FIXED** |

---

## 3. Mandatory & Bonus Deliverables Checklist

- `README.md`, `requirements.txt`, `.gitignore` — **PASS**
- `data/data_dictionary.md`, `reports/data_quality_report.md` — **PASS**
- `sql/01_data_quality.sql`, `sql/02_business_questions.sql`, `sql/03_unit_economics.sql`, `sql/04_experiment_analysis.sql` — **PASS**
- `reports/answer_table.md`, `reports/business_analysis_report.md`, `reports/experiment_report.md`, `reports/forecast_validation_report.md` — **PASS**
- `reports/Zippto_Final_Report.pdf` (5 pages) & `reports/CFO_Memo.pdf` (**strictly 1 page**) — **PASS**
- Complete Pytest suite (`28` automated tests across 6 test modules, including headless 7-page Streamlit `AppTest`) — **PASS**
