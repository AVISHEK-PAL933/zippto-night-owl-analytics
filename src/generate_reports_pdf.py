"""Phase 7: Generate publication-quality charts, Final Business Report PDF, and 1-page CFO Memo PDF.

Outputs:
- reports/figures/*.png (also embedded in README.md and PDF report)
- reports/Zippto_Final_Report.pdf (all 16 required sections with actual tables & charts)
- reports/CFO_Memo.pdf (strictly verified 1 page via pypdf / PyMuPDF)
"""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF for exact page-count & rendering verification
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from src.bonus_analysis import analyze_daytime_behaviour_of_night_customers, forecast_night_demand_4_weeks
from src.business_metrics import build_comparison_table, compute_python_business_questions, run_sql_business_questions
from src.config import REPORTS_DIR
from src.experiment_analysis import run_experiment_analysis
from src.unit_economics import compute_python_unit_economics, run_sql_unit_economics


FIG_DIR = REPORTS_DIR / "figures"


def _register_unicode_fonts() -> tuple[str, str, str]:
    """Register a Unicode TrueType font (supporting ₹, ≥, →, −) on Windows/Linux."""
    candidates = [
        (Path(r"C:\Windows\Fonts\segoeui.ttf"), Path(r"C:\Windows\Fonts\segoeuib.ttf"), Path(r"C:\Windows\Fonts\segoeuii.ttf")),
        (Path(r"C:\Windows\Fonts\arial.ttf"), Path(r"C:\Windows\Fonts\arialbd.ttf"), Path(r"C:\Windows\Fonts\ariali.ttf")),
        (Path(r"C:\Windows\Fonts\calibri.ttf"), Path(r"C:\Windows\Fonts\calibrib.ttf"), Path(r"C:\Windows\Fonts\calibrii.ttf")),
    ]
    for reg, bold, ital in candidates:
        if reg.exists() and bold.exists():
            pdfmetrics.registerFont(TTFont("UFont", str(reg)))
            pdfmetrics.registerFont(TTFont("UFont-Bold", str(bold)))
            if ital.exists():
                pdfmetrics.registerFont(TTFont("UFont-Italic", str(ital)))
            else:
                pdfmetrics.registerFont(TTFont("UFont-Italic", str(reg)))
            pdfmetrics.registerFontFamily("UFont", normal="UFont", bold="UFont-Bold", italic="UFont-Italic", boldItalic="UFont-Bold")
            return "UFont", "UFont-Bold", "UFont-Italic"
    return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"


FONT_REG, FONT_BOLD, _ = _register_unicode_fonts()


def generate_charts(ue_sql: dict, exp_res: dict, fc_res: dict) -> dict[str, Path]:
    """Generate clean high-DPI executive charts saved to reports/figures/."""
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 10.5, "axes.titleweight": "bold"})
    paths: dict[str, Path] = {}

    # 1. City Night vs Day CM per Order + Store Utilization
    cd = ue_sql["city_daypart"]
    night_c = cd[cd["daypart"] == "Night"].sort_values("cm_per_order")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.3), dpi=180)
    bars = ax1.barh(night_c["city"], night_c["cm_per_order"], color=["#dc2626", "#ef4444", "#f97316", "#f59e0b"])
    ax1.axvline(0, color="black", linewidth=0.9, linestyle="--")
    ax1.set_title("Night Contribution Margin / Order by City (₹)")
    ax1.set_xlabel("CM per Night Order (₹)")
    for b in bars:
        w = b.get_width()
        ax1.text(w - 1.5, b.get_y() + b.get_height() / 2, f"₹{w:.2f}", va="center", ha="right", color="white", fontweight="bold", fontsize=8.5)

    orders_per_sn = night_c["orders"] / 224.0
    ax2.barh(night_c["city"], orders_per_sn, color="#2563eb")
    ax2.axvline(47.22, color="#dc2626", linestyle="--", linewidth=1.2, label="Blended Break-Even (47.2)")
    ax2.axvline(37.11, color="#16a34a", linestyle=":", linewidth=1.4, label="₹25-Fee Break-Even (37.1)")
    ax2.set_title("Night Store Utilization (Orders / Store-Night)")
    ax2.set_xlabel("Avg Orders per Store-Night")
    ax2.set_xlim(0, 56)
    ax2.legend(fontsize=7.5, loc="lower right")
    plt.tight_layout()
    p1 = FIG_DIR / "city_night_profitability.png"
    fig.savefig(p1, bbox_inches="tight")
    plt.close(fig)
    paths["city_night"] = p1

    # 2. Hourly Demand & Contribution Margin (00..23 IST)
    hr = ue_sql["hourly"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.2), dpi=180)
    cols_ord = ["#1d4ed8" if n == "Night" else "#93c5fd" for n in hr["daypart"]]
    ax1.bar(hr["hour_ist"], hr["orders"], color=cols_ord)
    ax1.axvspan(-0.5, 3.5, color="#1e40af", alpha=0.10, label="Night Window (00-04 IST)")
    ax1.set_title("Post-Launch Delivered Orders by IST Hour")
    ax1.set_xlabel("Hour of Day (IST)")
    ax1.set_ylabel("Delivered Orders")
    ax1.legend(fontsize=7.5)

    cols_cm = ["#dc2626" if v < 0 else "#16a34a" for v in hr["cm_per_order"]]
    ax2.bar(hr["hour_ist"], hr["cm_per_order"], color=cols_cm)
    ax2.axhline(0, color="black", linewidth=0.8, linestyle="--")
    ax2.set_title("Hourly Contribution Margin per Order (₹)")
    ax2.set_xlabel("Hour of Day (IST)")
    ax2.set_ylabel("CM / Order (₹)")
    plt.tight_layout()
    p2 = FIG_DIR / "hourly_demand_and_margin.png"
    fig.savefig(p2, bbox_inches="tight")
    plt.close(fig)
    paths["hourly"] = p2

    # 3. Experiment Novelty Decay & Weekly Variable CM per User
    wk = exp_res["weekly"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.2), dpi=180)
    ax1.plot(wk["launch_week"], wk["freq_lift_pct"], marker="o", color="#1d4ed8", linewidth=2, label="Observed Weekly Lift %")
    z = np.polyfit(wk["launch_week"], wk["freq_lift_pct"], 1)
    ax1.plot(wk["launch_week"], np.polyval(z, wk["launch_week"]), linestyle="--", color="#dc2626", label=f"OLS Trend ({z[0]:.2f} pp/wk, p=0.002)")
    ax1.axhline(0, color="gray", linestyle=":")
    ax1.set_title("Experiment Novelty Decay: Weekly Frequency Lift (%)")
    ax1.set_xlabel("Launch Week (1 = W9 .. 8 = W16)")
    ax1.set_ylabel("Order Frequency Lift (%)")
    ax1.legend(fontsize=7.5)

    ax2.plot(wk["launch_week"], wk["ctrl_var_cm_per_user"], marker="s", color="#16a34a", linewidth=2, label="Control (₹25 Fee)")
    ax2.plot(wk["launch_week"], wk["treat_var_cm_per_user"], marker="o", color="#dc2626", linewidth=2, label="Free Delivery (₹0 Fee)")
    ax2.set_title("Weekly Variable Contribution Margin / Assigned User (₹)")
    ax2.set_xlabel("Launch Week")
    ax2.set_ylabel("Variable CM / User (₹)")
    ax2.legend(fontsize=7.5)
    plt.tight_layout()
    p3 = FIG_DIR / "experiment_novelty_and_margin.png"
    fig.savefig(p3, bbox_inches="tight")
    plt.close(fig)
    paths["experiment"] = p3

    # 4. 4-Week Night Demand Forecast (Bonus B)
    hist = fc_res["historical_daily"]
    fut = fc_res["future_daily_28d"]
    fig, ax = plt.subplots(figsize=(9.2, 2.9), dpi=180)
    x_hist = pd.to_datetime(hist["date"])
    x_fut = pd.to_datetime(fut["date"])
    ax.plot(x_hist, hist["night_orders"], color="#1d4ed8", linewidth=1.6, label="Historical Night Orders (56 Nights)")
    ax.plot(x_fut, fut["selected_forecast"], color="#16a34a", linewidth=2.0, linestyle="--", label="Selected 4-Week Forecast (7-Day MA, 3.46% WAPE)")
    ax.plot(x_fut, fut["forecast_dow_baseline"], color="#64748b", linewidth=1.2, linestyle=":", label="Day-of-Week Seasonal Mean (4.61% WAPE)")
    ax.fill_between(x_fut, fut["pi_95_low"], fut["pi_95_high"], color="#16a34a", alpha=0.15, label="95% Prediction Interval")
    ax.set_title("Historical Night Demand (56 Nights) & 4-Week Ahead Forecast (28 Nights)")
    ax.set_ylabel("Night Orders / Night")
    ax.legend(fontsize=7.5, loc="upper right")
    plt.tight_layout()
    p4 = FIG_DIR / "night_demand_forecast.png"
    fig.savefig(p4, bbox_inches="tight")
    plt.close(fig)
    paths["forecast"] = p4

    return paths


def _styled_table(data: list[list[str]], col_widths: list[float], font_size: float = 7.8) -> Table:
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
                ("FONTNAME", (0, 1), (-1, -1), FONT_REG),
                ("FONTSIZE", (0, 0), (-1, 0), font_size),
                ("FONTSIZE", (0, 1), (-1, -1), font_size),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    return t


def build_final_report_pdf(chart_paths: dict[str, Path], out_path: Path = REPORTS_DIR / "Zippto_Final_Report.pdf") -> int:
    """Build comprehensive multi-page Zippto_Final_Report.pdf covering all 16 required sections."""
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontName=FONT_BOLD, fontSize=15, textColor=colors.HexColor("#0f172a"), spaceAfter=5, spaceBefore=8)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName=FONT_BOLD, fontSize=11.5, textColor=colors.HexColor("#1e3a8a"), spaceBefore=9, spaceAfter=4)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontName=FONT_REG, fontSize=8.8, leading=12.4, textColor=colors.HexColor("#1e293b"), spaceAfter=4.5)
    callout = ParagraphStyle("Callout", parent=body, backColor=colors.HexColor("#eff6ff"), borderColor=colors.HexColor("#2563eb"), borderWidth=0.7, borderPadding=6, spaceBefore=4, spaceAfter=6)
    cell_p = ParagraphStyle("CellP", parent=body, fontSize=7.4, leading=9.6, spaceAfter=0)

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="Zippto Night Owl — End-to-End Analytics Final Report",
    )
    story = []

    # Cover / Header Banner
    story.append(Paragraph("ZIPPTO NIGHT OWL — END-TO-END DATA ANALYTICS REPORT", h1))
    story.append(Paragraph("<b>10-Minute Grocery Midnight–4 AM Launch Evaluation, Unit Economics & Free-Delivery RCT</b> · Data Window: 3 Aug – 22 Nov 2026 (16 Weeks)", body))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#1e3a8a"), spaceAfter=6))

    # 1. Executive Summary
    story.append(Paragraph("1. Executive Summary", h2))
    story.append(
        Paragraph(
            "Eight weeks after launching midnight–4 AM delivery across 16 night-enabled dark stores in Bengaluru, Mumbai, Gurugram, and Hyderabad "
            "(28 Sep – 22 Nov 2026), Zippto fulfilled <b>29,343 cleaned night orders</b> (16.89% of post-launch volume) with superior on-time SLA "
            "(<b>80.31%</b> night vs <b>66.58%</b> day) and strong customer habit formation (<b>85.72%</b> repeat rate among 8,968 night adopters, with no "
            "observed reduction in daytime ordering). Financially, however, night operations lost <b>₹6,31,513.43 (−₹21.52/order)</b> versus <b>+₹97.17/order</b> during the day. "
            "Decomposing unit economics and the 42,000-user randomized free-delivery experiment reveals two root causes: (1) waiving the ₹25 night delivery fee "
            "for half of users accounted for <b>82.3% of all night losses (−₹5,19,456.91 vs −₹1,12,056.52 in control)</b> while its order-frequency lift decayed "
            "linearly from <b>+36.57% in Week 1 to −0.03% (p = 0.994) in Week 8</b>; and (2) Hyderabad (−₹52.14/order) and Gurugram (−₹50.65/order) operate at half "
            "the ~47 orders/store-night needed to cover ₹2,300/night fixed store overhead. <b>Recommendation: Restructure, do not shut down</b>—end unconditional "
            "free delivery immediately (lowering break-even to 37.1 orders/store-night, which turns Bengaluru and Mumbai immediately profitable) and consolidate "
            "Hyderabad and Gurugram from 4 to 2 night hub stores per city.",
            callout,
        )
    )

    # 2. Business Problem & 3. Dataset Overview
    story.append(Paragraph("2. Business Problem & 3. Dataset Overview", h2))
    story.append(
        Paragraph(
            "<b>Business Questions:</b> Leadership asked three core questions: (i) Is 00:00–04:00 IST delivery profitable? (ii) Does it build durable customer habits? "
            "(iii) Does waiving the ₹25 night delivery fee improve business performance? All definitions follow <i>questions.md</i> and <i>cost_sheet.json</i> verbatim: "
            "Night = 00:00–04:00 IST; Launch = 28 Sep 2026 00:00 IST (Week 9); Analysis population = cleaned, non-test DELIVERED orders.",
            body,
        )
    )
    ds_tbl = [
        ["Dataset File", "Raw Rows", "Cleaned / Active", "Grain & Verified Integrity"],
        ["orders.csv", "3,40,249", "3,16,981 delivered", "16 weeks (3 Aug–22 Nov 2026); +10,005 refunds (-R), +8,661 cancelled"],
        ["customers.csv", "42,000", "42,000", "100% PK unique; 4 canonical cities; 0 real orders unmatched"],
        ["experiment_assignment.csv", "42,000", "42,000", "21,098 free_delivery vs 20,902 control; assigned 2026-09-28 (1:1 match)"],
        ["stores.csv / riders.csv", "28 / 240", "28 / 240", "7 stores/city (4 night_enabled=True/city = 16 total); 60 riders/city"],
        ["cost_sheet.json & rider CSV", "4 keys / 24 hrs", "Verified", "22% goods margin; ₹7 packaging; ₹2,300/store-night; ₹58/₹42/₹34 rider"],
    ]
    story.append(_styled_table(ds_tbl, [38 * mm, 22 * mm, 30 * mm, 90 * mm]))

    # 4. Data-Quality Issues and Cleaning Decisions
    story.append(Paragraph("4. Data-Quality Issues & Cleaning Audit", h2))
    dq_tbl = [
        ["Planted Issue", "Raw Affected", "Cleaning Rule & Audit Verification", "Retained / Removed"],
        ["Duplicate order_id rows", "3,702 rows", "1,133 exact + 2,569 cross-system (app IST vs legacy_pos UTC) & spelling duplicates; 0 business conflicts. Retained app copy. (3,685 non-test + 17 test duplicates).", "−3,702 removed (3,36,547 unique IDs)"],
        ["Test orders (C_TEST_QA)", "917 raw rows", "is_test=True (customer_id=C_TEST_QA); 17 were already removed in raw dedup, leaving 900 unique test orders removed.", "−900 removed (3,35,647 non-test)"],
        ["Mixed UTC & IST timestamps", "1,02,224 UTC", "100% of legacy_pos had ISO 'Z' UTC timestamps; converted to Asia/Kolkata (+05:30). 2,38,025 app rows localized as IST.", "3,40,249 normalized; 0 parse errors"],
        ["City spelling / whitespace", "1,02,359 rows", "Mapped 13 raw variants (incl. trailing spaces 'bengaluru ', 'hyderabad ', aliases BLR/Bombay/Gurgaon/Hyd) to 4 cities.", "0 mismatches vs stores.csv"],
        ["Negative refund rows (-R)", "10,128 raw", "10,005 unique REFUNDED rows with negative GMV & '-R' suffix linked 1:1 to parent DELIVERED order_id (not counted as orders).", "10,005 linked; 8,661 CANCELLED split"],
    ]
    story.append(
        _styled_table(
            [[Paragraph(c, cell_p) if r > 0 and i == 2 else c for i, c in enumerate(row)] for r, row in enumerate(dq_tbl)],
            [36 * mm, 22 * mm, 82 * mm, 40 * mm],
        )
    )

    # 5 & 6. All 12 Business Questions, Answers & SQL Query References
    story.append(Paragraph("5 & 6. All 12 Business Questions, Verified Answers & SQL References", h2))
    story.append(Paragraph("Every SQL query in <i>sql/02_business_questions.sql</i> was cross-validated against independent Pandas logic (<i>src/business_metrics.py</i>) with <b>0.0 numerical discrepancy across all 22 metrics</b>:", body))
    q_tbl = [
        ["Q#", "Business Question", "Verified Result (SQL = Python, diff = 0.0)", "SQL Reference"],
        ["Q1", "Cleaned delivered orders (all 16 weeks)", "3,16,981 delivered orders (1,43,255 pre-launch + 1,73,726 post-launch)", "02_business_questions.sql → Q1"],
        ["Q2", "Net GMV (GMV − refunds) by city since launch", "1. Bengaluru ₹3,21,23,771.74 | 2. Mumbai ₹2,91,64,027.49 | 3. Gurugram ₹1,70,17,372.66 | 4. Hyderabad ₹1,68,15,852.52", "02_business_questions.sql → Q2"],
        ["Q3", "Night-order share (%) since launch", "16.8904% (29,343 night / 1,73,726 total post-launch orders)", "02_business_questions.sql → Q3"],
        ["Q4", "Average Order Value (GMV) since launch", "Night: ₹475.08 | Day: ₹575.30 (−17.42% smaller night baskets)", "02_business_questions.sql → Q4"],
        ["Q5", "On-time delivery % (delivered <= promised)", "Night: 80.3122% (23,566/29,343) | Day: 66.5840% (96,136/1,44,383)", "02_business_questions.sql → Q5"],
        ["Q6", "Contribution margin / order (incl. 0-order nights)", "Night: −₹21.52 (−₹6,31,513.43 total) | Day: +₹97.17 (+₹1,40,30,313.76)", "02_business_questions.sql → Q6"],
        ["Q7", "City with most negative night CM / order", "Hyderabad: −₹52.14 (Gurugram −₹50.65, Mumbai −₹9.41, Bengaluru −₹1.77)", "02_business_questions.sql → Q7"],
        ["Q8", "Night repeat rate (2+ / 1+ night customers)", "85.7159% (7,687 repeat / 8,968 active night customers)", "02_business_questions.sql → Q8"],
        ["Q9", "Refund rate (refunded GMV / GMV %)", "Night: 2.7188% (₹3.79L / ₹1.39Cr) | Day: 1.8104% (₹15.04L / ₹8.31Cr)", "02_business_questions.sql → Q9"],
        ["Q10", "Duplicate order rows removed", "3,702 raw duplicate rows (1,133 exact + 2,569 cross-system; 3,685 non-test)", "02_business_questions.sql → Q10"],
        ["Q11", "Raw rows stamped in UTC", "1,02,224 raw rows (100% of source_system = 'legacy_pos')", "02_business_questions.sql → Q11"],
        ["Q12", "Experiment night orders / assigned user & lift", "Free Delivery: 0.746706 vs Control: 0.650129 → +14.8550% lift (+0.0966/user)", "02_business_questions.sql → Q12"],
    ]
    story.append(
        _styled_table(
            [[Paragraph(c, cell_p) if r > 0 and i in (1, 2) else c for i, c in enumerate(row)] for r, row in enumerate(q_tbl)],
            [10 * mm, 52 * mm, 76 * mm, 42 * mm],
        )
    )

    story.append(PageBreak())

    # 7 & 8. Unit Economics & City-Wise Profitability
    story.append(Paragraph("7 & 8. Unit Economics, Fixed Store-Night Overhead & City Profitability", h2))
    story.append(
        Paragraph(
            "<b>Revenue & Store-Night Verification:</b> Per <i>cost_sheet.json</i>, <code>Net Revenue = 0.22 × (GMV − discount) + delivery_fee</code>, where 0.22 is "
            "Zippto's 22% retail gross margin on goods. Fixed night store cost (₹2,300/store-night) was evaluated on a complete <code>16 night-enabled stores × 56 "
            "post-launch calendar nights = 896 store-nights</code> grid (₹20,60,800 total; ₹5,15,200/city). Every store received 10–66 orders per night (<b>0 zero-order "
            "store-nights</b>, though our grid enforces fixed-cost charging even when 0 orders occur). Even under stricter refund sensitivities—deducting 22% goods "
            "margin on refunds (−₹24.36/order) or 100% of refunded GMV (−₹34.44/order)—night remains margin-negative overall.",
            body,
        )
    )
    ue_tbl = [
        ["Segment / City", "Night Orders", "Orders / Store-Night", "Net Rev / Ord", "Rider + Pkg", "Var CM / Ord", "Fixed Store / Ord", "Net CM / Ord", "Break-Even Ord/Night"],
        ["Hyderabad (Worst)", "5,061", "22.59", "₹114.65", "₹65.00", "+₹49.65", "₹101.80", "−₹52.14", "46.32 (36.8 @ ₹25 fee)"],
        ["Gurugram", "5,239", "23.39", "₹112.68", "₹65.00", "+₹47.68", "₹98.34", "−₹50.65", "48.23 (37.7 @ ₹25 fee)"],
        ["Mumbai", "8,973", "40.06", "₹113.01", "₹65.00", "+₹48.01", "₹57.42", "−₹9.41", "47.91 (37.5 @ ₹25 fee)"],
        ["Bengaluru (SBEN01 ~BE +₹0.25)", "10,070", "44.96", "₹114.39", "₹65.00", "+₹49.39", "₹51.16", "−₹1.77", "46.57 (36.7 @ ₹25 fee)"],
        ["All Night (00–04 IST)", "29,343", "32.75", "₹113.71", "₹65.00", "+₹48.71", "₹70.23", "−₹21.52", "47.22 (37.1 @ ₹25 fee)"],
        ["All Day (04–24 IST)", "1,44,383", "—", "₹138.99", "₹41.81", "+₹97.17", "₹0.00", "+₹97.17", "Already +₹1.40 Cr CM"],
    ]
    story.append(_styled_table(ue_tbl, [34 * mm, 17 * mm, 21 * mm, 18 * mm, 17 * mm, 18 * mm, 20 * mm, 17 * mm, 28 * mm], font_size=7.0))
    story.append(Spacer(1, 3))
    story.append(Image(str(chart_paths["city_night"]), width=178 * mm, height=64 * mm))

    # 9. Night versus Day Analysis
    story.append(Paragraph("9. Night vs Day Operational Analysis", h2))
    story.append(
        Paragraph(
            "Demand within the night window is heavily front-loaded: <b>41.9%</b> of night orders occur in 00:00–00:59 (12,281 orders), <b>30.0%</b> in 01:00–01:59 "
            "(8,796), <b>18.1%</b> in 02:00–02:59 (5,303), and only <b>10.1%</b> in 03:00–03:59 (2,963); 0 orders are placed between 04:00 and 05:59 IST. "
            "While night achieves +13.73 pp higher on-time SLA (80.31% vs 66.58%), night baskets are 17.4% smaller (₹475.08 vs ₹575.30) and suffer a 1.5× higher "
            "refund rate (2.72% vs 1.81%), indicating overnight picking/freshness quality gaps.",
            body,
        )
    )
    story.append(Image(str(chart_paths["hourly"]), width=178 * mm, height=60 * mm))

    story.append(PageBreak())

    # 10, 11 & 12. Experiment Analysis, Statistical Significance & Novelty Effect
    story.append(Paragraph("10, 11 & 12. Free-Delivery Experiment, 5,000-Bootstrap Inference & Novelty Decay", h2))
    story.append(
        Paragraph(
            "<b>Randomization Validation (N = 42,000 users):</b> Balanced across arms (21,098 free_delivery vs 20,902 control; SRM χ² = 0.91, p = 0.339), "
            "cities (χ² = 2.41, p = 0.493), pre-launch orders/user (3.408 vs 3.414, p = 0.826), and pre-launch GMV/user (₹1,961.78 vs ₹1,972.91, p = 0.534), "
            "with only a minor +1.05 pp difference in binary pre-launch active incidence (86.82% vs 85.77%, p = 0.0017). Inference uses user-level aggregation "
            "and 5,000 user-cluster bootstrap resamples (seed = 42):",
            body,
        )
    )
    exp_tbl = [
        ["Experiment Metric (User = Unit)", "Free Delivery", "Control (₹25)", "Effect (Lift)", "95% Confidence Interval", "P-Value & Verdict"],
        ["Conversion Rate (>=1 night order)", "21.53% (4,542)", "21.18% (4,426)", "+0.35 pp (+1.67%)", "[−0.43 pp, +1.14 pp]", "p = 0.3773 (Not Sig.)"],
        ["Night Orders / Assigned User", "0.7467 (15,754)", "0.6501 (13,589)", "+0.0966 (+14.86%)", "[+0.0678, +0.1262]", "p = 1.66e-10 (Sig. +)"],
        ["Average Order Value (GMV)", "₹475.54", "₹474.54", "+₹0.99 (+0.21%)", "[−₹4.19, +₹6.22]", "p = 0.7111 (Not Sig.)"],
        ["Variable CM / Night Order", "₹37.26", "₹61.99", "−₹24.73 (−39.89%)", "[−₹25.87, −₹23.57]", "p < 1e-15 (Sig. Loss)"],
        ["Variable CM / Assigned User", "₹27.82", "₹40.30", "−₹12.48 (−30.96%)", "[−₹14.19, −₹10.80]", "p = 5.50e-48 (Sig. Loss)"],
        ["Total Fully-Allocated Night CM", "−₹5,19,456.91", "−₹1,12,056.52", "82.3% of night loss", "Waived ₹3,93,850 fees", "−₹2.63L causal profit hit"],
    ]
    story.append(_styled_table(exp_tbl, [44 * mm, 24 * mm, 24 * mm, 28 * mm, 32 * mm, 28 * mm], font_size=7.2))
    story.append(Spacer(1, 3))
    story.append(Image(str(chart_paths["experiment"]), width=178 * mm, height=60 * mm))
    story.append(
        Paragraph(
            "<b>Novelty Effect Proof:</b> Weekly order-frequency lift decayed at <b>−4.26 pp/week (R² = 0.8145, p = 0.00215)</b>—falling from <b>+36.57% in Week 1</b> "
            "and <b>+27.19% in Week 2</b> to <b>+7.47% (p = 0.062) in Week 7</b> and <b>−0.03% (0.08423 vs 0.08425, p = 0.994) in Week 8</b>. Meanwhile, control "
            "demand remained rock-steady (~0.080–0.084 orders/user/week), proving night habits persist organically at a ₹25 delivery fee.",
            body,
        )
    )

    # 13. Bonus Findings (Daytime Behaviour & 4-Week Demand Forecast)
    story.append(Paragraph("13. Integrated Business Findings, Daytime Spillover & 4-Week Demand Forecast", h2))
    story.append(
        Paragraph(
            "<b>Daytime Behaviour (Bonus A, Observational):</b> Night adopters (8,968 users; 3.27 night orders/adopter) placed <b>3.439</b> post-launch daytime "
            "orders/user (₹1,976.54 GMV) vs <b>3.437</b> (₹1,978.02 GMV) for non-night users (Welch p = 0.960; diff-in-diff vs pre-launch p = 0.089)—an "
            "observational association showing no evidence of daytime substitution. "
            "<b>4-Week Night Demand Forecast (Bonus B, Anchored at 22 Nov 2026 Cutoff):</b> On a 42-night train / 14-night holdout split (Weeks 15–16), a trailing "
            "7-day moving average achieved <b>3.46% WAPE (MAE = 17.54 orders/night; 92.9% empirical 95% PI holdout coverage)</b>, outperforming the full-history "
            "Day-of-Week seasonal mean (4.61% WAPE) because Weeks 9–10 included the novelty surge. Post-cutoff demand (23 Nov–20 Dec 2026, Weeks 17–20) projects "
            "at <b>505.43 orders/night (3,538.00 orders/week)</b>.",
            body,
        )
    )
    story.append(Image(str(chart_paths["forecast"]), width=178 * mm, height=54 * mm))

    # 14. Limitations & 15. AI Judgment
    story.append(Paragraph("14. Limitations & 15. AI Judgment (Validation & Real Bug Caught)", h2))
    story.append(
        Paragraph(
            "<b>Limitations:</b> (1) 8-week post-launch window limits >2-month retention/LTV observation; (2) fixed dark-store costs (₹2,300/night) operate at the "
            "store level rather than user level; (3) cost_sheet.json leaves supplier recovery on refunded GMV unspecified (addressed via 22% and 100% sensitivities).",
            body,
        )
    )
    story.append(
        Paragraph(
            "<b>AI Judgment — Assistance, Validation & Genuine Errors Caught:</b> AI accelerated boilerplate scaffolding for cleaning modules, Plotly/Streamlit layouts, "
            "and vectorized bootstrap helpers. Every calculation was locked down via independent SQLite-vs-Pandas parity tests (22 metrics) and synthetic edge-case "
            "fixtures. <b>Genuine AI Failure Detected & Corrected:</b> In the initial draft of <i>sql/04_experiment_analysis.sql</i>, the AI joined "
            "<code>experiment_assignment LEFT JOIN orders_delivered ... CROSS JOIN cost_params p</code> and computed <code>SUM(p.packaging_cost_per_order)</code>. "
            "Because non-converting users still produce one row in a <code>LEFT JOIN</code>, SQLite summed the ₹7.00 constant across 33,032 zero-order users—reporting "
            "treatment Variable CM/user as <b>₹22.33 instead of ₹27.82</b> (a ₹5.49 error!) and triggering a 1.23-billion-row nested-loop index scan. Our automated test "
            "<code>test_randomization_and_sql_python_parity</code> immediately failed on the ₹5.49 discrepancy. Pre-aggregating <code>orders_delivered</code> by "
            "<code>customer_id</code> inside a CTE prior to the <code>LEFT JOIN</code> eliminated NULL-row constant inflation, matched Python to 0.0000, and cut "
            "query execution time by >3,000×.",
            callout,
        )
    )

    # 16. Final Recommendations
    story.append(Paragraph("16. Final Strategic Recommendations", h2))
    rec_tbl = [
        ["Action Lever", "Target Scope", "Concrete Operational Change", "Quantified 8-Week Financial Impact"],
        ["1. End Unconditional Free Delivery", "All 4 Cities", "Restore ₹25 night fee (keep free delivery only as a 1st-try onboarding voucher or >=₹650 basket threshold).", "+₹2,63,248 variable CM recovery (lifts unit var CM to ₹61.99; drops break-even to 37.1 ord/night)"],
        ["2. Scale Profitable Metro Cores", "Bengaluru & Mumbai", "Retain all 8 night stores (44.96 & 40.06 ord/night already exceed the 37.1 break-even once ₹25 fee is restored).", "Flips Bengaluru + Mumbai from −₹1.02L loss to +₹1.42L positive night contribution margin"],
        ["3. Consolidate Low-Density Stores", "Hyderabad & Gurugram", "Consolidate from 4 to 2 night hub stores/city (15-min SLA radius) for a 6-week trial; exit 03:00–04:00 if <40 ord/night.", "Saves ₹5,15,200 fixed store cost per 8 weeks while retaining ~80–90% of city night orders"],
        ["4. Fix Night Quality / Refunds", "All 16 Night Stores", "Audit overnight SKU freshness & pre-dispatch QC to bring 2.72% night refund rate down to 1.81% day benchmark.", "Protects ~₹1.27L gross refunded GMV per 8 weeks"],
    ]
    story.append(
        _styled_table(
            [[Paragraph(c, cell_p) if r > 0 and i in (2, 3) else c for i, c in enumerate(row)] for r, row in enumerate(rec_tbl)],
            [36 * mm, 28 * mm, 64 * mm, 52 * mm],
        )
    )

    doc.build(story)
    with fitz.open(out_path) as pdf:
        return len(pdf)


def build_cfo_memo_pdf(out_path: Path = REPORTS_DIR / "CFO_Memo.pdf") -> int:
    """Build strictly 1-page executive CFO Memo PDF and verify page_count == 1."""
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("MemoTitle", parent=styles["Heading1"], fontName=FONT_BOLD, fontSize=13.0, textColor=colors.HexColor("#0f172a"), spaceAfter=2)
    meta_s = ParagraphStyle("MemoMeta", parent=styles["BodyText"], fontName=FONT_REG, fontSize=8.0, leading=10.2, textColor=colors.HexColor("#334155"), spaceAfter=3.5)
    sec_s = ParagraphStyle("MemoSec", parent=styles["Heading2"], fontName=FONT_BOLD, fontSize=9.5, textColor=colors.HexColor("#1e3a8a"), spaceBefore=5.0, spaceAfter=2.0)
    body_s = ParagraphStyle("MemoBody", parent=styles["BodyText"], fontName=FONT_REG, fontSize=7.9, leading=10.5, textColor=colors.HexColor("#1e293b"), spaceAfter=2.8)
    dec_s = ParagraphStyle("MemoDec", parent=body_s, backColor=colors.HexColor("#eff6ff"), borderColor=colors.HexColor("#1d4ed8"), borderWidth=0.8, borderPadding=5, spaceBefore=2, spaceAfter=4)
    cell_s = ParagraphStyle("MemoCell", parent=body_s, fontSize=7.3, leading=9.2, spaceAfter=0)

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=11 * mm,
        bottomMargin=11 * mm,
        title="Zippto Night Owl — One-Page CFO Decision Memo",
    )
    story = [
        Paragraph("MEMORANDUM — ZIPPTO NIGHT OWL (00:00–04:00 IST) FINANCIAL & EXPERIMENT REVIEW", title_s),
        Paragraph("<b>TO:</b> Chief Financial Officer, Zippto &nbsp;|&nbsp; <b>FROM:</b> Data Analytics & BI &nbsp;|&nbsp; <b>DATE:</b> Dec 2026 &nbsp;|&nbsp; <b>DATA:</b> 3,16,981 Cleaned Orders (8 Post-Launch Weeks)", meta_s),
        HRFlowable(width="100%", thickness=1.0, color=colors.HexColor("#1e3a8a"), spaceAfter=4),
        Paragraph("1. BUSINESS DECISION: RESTRUCTURE & REPRICE — DO NOT SHUT DOWN NIGHT DELIVERY", sec_s),
        Paragraph(
            "<b>Decision:</b> (1) <b>Immediately terminate unconditional free night delivery</b> across all cities and restore the standard ₹25 night delivery fee; "
            "(2) <b>Continue full 4-store night operations in Bengaluru and Mumbai</b>, which turn immediately profitable once the ₹25 fee is restored; and "
            "(3) <b>Consolidate Hyderabad and Gurugram from 4 night stores to 2 central hub stores per city</b> on a 6-week break-even gate (≥38 orders/store-night).",
            dec_s,
        ),
        Paragraph("2. THREE EVIDENCE-BASED FINDINGS", sec_s),
        Paragraph(
            "• <b>Finding 1 — Night has healthy variable economics (+₹48.71/order) & sticky habits (85.72% repeat), failing only on fixed-store utilization in 2 cities:</b> "
            "Across 29,343 night orders (16.89% of post-launch volume; 80.31% on-time SLA vs 66.58% day; observational daytime frequency unchanged at 3.439 vs 3.437 day orders/user, p=0.96), "
            "night generated +₹14.29L variable margin against ₹20.61L fixed store overhead (16 stores × 56 nights × ₹2,300; 0 zero-order nights) = <b>−₹6.32L (−₹21.52/order)</b>. "
            "Hyderabad (<b>−₹52.14/order</b>, 22.6 ord/store-night) and Gurugram (<b>−₹50.65/order</b>, 23.4 ord/store-night) caused <b>83.8% (−₹5.29L)</b> of total losses, whereas "
            "Bengaluru (−₹1.77/order, 45.0 ord/night; store <i>SBEN01</i> essentially break-even at +₹0.25/order) and Mumbai (−₹9.41/order, 40.1 ord/night) sit just shy of blended break-even (47.2 ord/night).",
            body_s,
        ),
        Paragraph(
            "• <b>Finding 2 — Free delivery destroyed ₹2.63L of causal profit and accounted for 82.3% of all night losses:</b> In our 42,000-user RCT (21,098 treatment vs "
            "20,902 control), waiving the ₹25 fee failed to lift user conversion (21.53% vs 21.18%, <b>p = 0.377</b>) or AOV (₹475.54 vs ₹474.54, <b>p = 0.711</b>). While cumulative "
            "order frequency rose +14.86% (0.7467 vs 0.6501 ord/user, p = 1.66e-10), unit variable margin fell 40% (₹61.99 → ₹37.26), cutting Variable CM/assigned user by "
            "<b>−₹12.48 (95% CI [−₹14.19, −₹10.80], p = 5.5e-48)</b>. Fully allocated, treatment lost <b>−₹5.19L</b> vs just <b>−₹1.12L</b> in control.",
            body_s,
        ),
        Paragraph(
            "• <b>Finding 3 — The free-delivery volume lift was a temporary novelty effect that decayed to zero by Week 8:</b> Weekly frequency lift declined linearly at "
            "<b>−4.26 pp/week (R² = 0.815, p = 0.0022)</b>—dropping from <b>+36.57% in Week 1</b> and <b>+27.19% in Week 2</b> to <b>−0.03% (p = 0.994) in Week 8</b>, while control "
            "demand held steady (~0.084 ord/user/week). Continuing free delivery subsidizes 100% inframarginal orders.",
            body_s,
        ),
    ]

    summary_tbl = [
        ["City / Portfolio (8-Week Basis)", "Night Orders", "Ord / Store-Night", "Actual Night CM", "CM / Order", "Post-Fix Action & Break-Even Impact (@ ₹61.99 Ctrl Var CM)"],
        ["Bengaluru (4 night stores)", "10,070", "44.96", "−₹17,816", "−₹1.77", "Keep 4 stores + ₹25 fee → 45.0 > 37.1 BE → turns +₹1.09L profitable"],
        ["Mumbai (4 night stores)", "8,973", "40.06", "−₹84,422", "−₹9.41", "Keep 4 stores + ₹25 fee → 40.1 > 37.1 BE → turns +₹0.41L profitable"],
        ["Gurugram (4 → 2 hub stores)", "5,239", "23.39", "−₹2,65,380", "−₹50.65", "Cut to 2 hubs (saves ₹2.58L fixed cost) + ₹25 fee → ~40+ ord/hub-night"],
        ["Hyderabad (4 → 2 hub stores)", "5,061", "22.59", "−₹2,63,896", "−₹52.14", "Cut to 2 hubs (saves ₹2.58L fixed cost) + ₹25 fee; exit if <37 ord/night"],
        ["Total Night Portfolio", "29,343", "32.75", "−₹6,31,513", "−₹21.52", "Projected 8-wk swing of ~+₹7.7L (flips portfolio net margin-positive)"],
    ]
    story.append(
        _styled_table(
            [[Paragraph(c, cell_s) if r > 0 and i == 5 else c for i, c in enumerate(row)] for r, row in enumerate(summary_tbl)],
            [36 * mm, 16 * mm, 21 * mm, 20 * mm, 15 * mm, 74 * mm],
            font_size=7.1,
        )
    )

    story.append(Paragraph("3. KEY RISKS & MITIGATIONS", sec_s))
    story.append(
        Paragraph(
            "• <b>Catchment SLA Stretch in Hyderabad/Gurugram:</b> Serving a city from 2 night hubs increases travel distance; mitigate by shifting night promised SLA from "
            "10 to 15 minutes on outer-zone pincodes (night currently has a +13.7 pp SLA buffer at 80.31% on-time).<br/>"
            "• <b>Higher Night Refund Rate (2.72% vs 1.81% Day):</b> Under full-refund absorption, night CM worsens by −₹12.92/order; mandate pre-shift perishable QC.<br/>"
            "• <b>Fee-Shock Churn:</b> Week-8 data shows treatment and control ordering identically (0.0842 ord/user); mitigate by offering free night delivery only on baskets ≥₹650 (lifting AOV from ₹475 toward day's ₹575).",
            body_s,
        )
    )

    story.append(Paragraph("4. IMMEDIATE 30/60-DAY EXECUTION ROADMAP", sec_s))
    story.append(
        Paragraph(
            "<b>Day 1:</b> Sunset unconditional free night delivery; set standard ₹25 night fee (optional free-delivery threshold ≥₹650 GMV). &nbsp;"
            "<b>Day 7:</b> Consolidate Hyderabad (SHYD02/03) and Gurugram (SGUR01/02) to 2 central night hubs/city; deploy night picking QC checklist. &nbsp;"
            "<b>Day 45 Gate:</b> Require every active night store to clear ≥38 orders/night and ≥+₹5/order net CM (after refund margin deduction), or reallocate hours to 00:00–02:00 peak (71.9% of night volume).",
            body_s,
        )
    )

    doc.build(story)
    with fitz.open(out_path) as pdf:
        n_pages = len(pdf)
    if n_pages != 1:
        raise RuntimeError(f"CFO_Memo.pdf must be strictly 1 page, got {n_pages} pages!")
    return n_pages


def main() -> None:
    ue_sql = run_sql_unit_economics()
    exp_res = run_experiment_analysis(n_boot=5000, seed=42)
    fc_res = forecast_night_demand_4_weeks()

    charts = generate_charts(ue_sql, exp_res, fc_res)
    n_final = build_final_report_pdf(charts)
    n_memo = build_cfo_memo_pdf()
    print(f"Generated Zippto_Final_Report.pdf ({n_final} pages) and CFO_Memo.pdf ({n_memo} page).")
    for k, p in charts.items():
        print(f"  Chart [{k}]: {p} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
