"""Phase 3: Execute all 12 business questions via SQL and cross-validate in Python.

Optimized to load the cleaned dataset / SQLite connection once and reuse intermediate
results across comparison tables and validation checks.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import AUDIT_DATA_DIR, DB_PATH, PROCESSED_DATA_DIR, RAW_DATA_DIR, SQL_DIR


def _load_sql_statements(sql_path: Path) -> list[str]:
    """Split a .sql file into individual executable SELECT statements."""
    text = sql_path.read_text(encoding="utf-8")
    statements = []
    for chunk in text.split(";"):
        lines = [ln for ln in chunk.splitlines() if not ln.strip().startswith("--")]
        stmt = "\n".join(lines).strip()
        if stmt:
            statements.append(stmt)
    return statements


def run_sql_business_questions(
    db_path: Path = DB_PATH, sql_path: Path = SQL_DIR / "02_business_questions.sql"
) -> dict[str, pd.DataFrame]:
    """Execute all 12 SQL queries from sql/02_business_questions.sql using one connection."""
    stmts = _load_sql_statements(sql_path)
    if len(stmts) != 12:
        raise ValueError(f"Expected 12 SQL statements in {sql_path}, found {len(stmts)}.")
    results: dict[str, pd.DataFrame] = {}
    with sqlite3.connect(db_path) as conn:
        for i, stmt in enumerate(stmts, start=1):
            results[f"Q{i}"] = pd.read_sql_query(stmt, conn)
    return results


def compute_metrics_from_frames(
    delivered: pd.DataFrame,
    stores: pd.DataFrame,
    rider_cost: pd.DataFrame,
    exp: pd.DataFrame,
    cost_sheet: dict[str, Any],
    q10_dups_removed: int,
    q11_raw_utc_rows: int,
) -> dict[str, Any]:
    """Pure in-memory Python calculation of all 12 business questions (unit-testable)."""
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    store_cost_night = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    df = delivered.copy()
    for c in ["is_night", "since_launch", "is_refunded"]:
        if c in df.columns:
            df[c] = df[c].astype(bool)

    # Q1: All 16 weeks cleaned delivered orders
    q1 = int(df["order_id"].nunique())

    # Filter once to since-launch (created_at_ist >= 2026-09-28 00:00:00 IST)
    sl = df[df["since_launch"]].copy()
    sl = sl.merge(rider_cost, left_on="hour_ist", right_on="hour", how="left")
    sl["net_revenue"] = gm_rate * (sl["gmv"] - sl["discount"]) + sl["delivery_fee"]

    # Complete post-launch night calendar (incl. zero-order store-nights)
    all_dates = pd.date_range(
        pd.Timestamp("2026-09-28"),
        pd.Timestamp(sl["order_date_ist"].max()),
        freq="D",
    )
    n_nights = len(all_dates)
    night_stores = stores[stores["night_enabled"].astype(bool)]
    total_store_nights = len(night_stores) * n_nights
    total_night_store_cost = total_store_nights * store_cost_night

    # Q2: Net GMV by city since launch
    q2 = (
        sl.groupby("city", as_index=False)
        .agg(
            delivered_orders=("order_id", "nunique"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refunded_gmv", "sum"),
        )
        .assign(
            gross_gmv=lambda d: d["gross_gmv"].round(2),
            refunded_gmv=lambda d: d["refunded_gmv"].round(2),
            net_gmv=lambda d: (d["gross_gmv"] - d["refunded_gmv"]).round(2),
        )
        .sort_values("net_gmv", ascending=False)
        .reset_index(drop=True)
    )

    night_sl = sl[sl["is_night"]]
    day_sl = sl[~sl["is_night"]]

    # Q3: Night-order share since launch
    q3_share = round(100.0 * len(night_sl) / len(sl), 4)

    # Q4: AOV (GMV) since launch
    q4_night = round(float(night_sl["gmv"].mean()), 2)
    q4_day = round(float(day_sl["gmv"].mean()), 2)

    # Q5: On-time delivery % since launch
    q5_night = round(100.0 * float((night_sl["delivered_minutes"] <= night_sl["promised_minutes"]).mean()), 4)
    q5_day = round(100.0 * float((day_sl["delivered_minutes"] <= day_sl["promised_minutes"]).mean()), 4)

    # Q6: Contribution margin per order since launch
    cm_night_total = (
        night_sl["net_revenue"].sum()
        - night_sl["rider_cost_per_order"].sum()
        - len(night_sl) * pkg_cost
        - total_night_store_cost
    )
    cm_day_total = (
        day_sl["net_revenue"].sum()
        - day_sl["rider_cost_per_order"].sum()
        - len(day_sl) * pkg_cost
    )
    q6_night = round(float(cm_night_total / len(night_sl)), 2)
    q6_day = round(float(cm_day_total / len(day_sl)), 2)

    # Q7: Worst city by night contribution margin per order
    stores_per_city = night_stores.groupby("city")["store_id"].nunique().to_dict()
    city_agg = night_sl.groupby("city", as_index=False).agg(
        night_orders=("order_id", "nunique"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost_per_order", "sum"),
    )
    city_agg["store_cost"] = city_agg["city"].map(stores_per_city).fillna(0) * n_nights * store_cost_night
    city_agg["total_cm"] = (
        city_agg["net_revenue"]
        - city_agg["rider_cost"]
        - city_agg["night_orders"] * pkg_cost
        - city_agg["store_cost"]
    )
    city_agg["cm_per_night_order"] = (city_agg["total_cm"] / city_agg["night_orders"]).round(2)
    q7_df = city_agg.sort_values("cm_per_night_order").reset_index(drop=True)

    # Q8: Night repeat rate since launch
    cust_night_counts = night_sl.groupby("customer_id")["order_id"].nunique()
    q8_repeat_pct = round(100.0 * float((cust_night_counts >= 2).mean()), 4)

    # Q9: Refund rate (refunded GMV / GMV * 100) since launch
    q9_night = round(100.0 * float(night_sl["refunded_gmv"].sum() / night_sl["gmv"].sum()), 4)
    q9_day = round(100.0 * float(day_sl["refunded_gmv"].sum() / day_sl["gmv"].sum()), 4)

    # Q12: Experiment night orders per assigned user & % lift
    user_night = night_sl.groupby("customer_id")["order_id"].nunique().rename("night_orders")
    exp_m = exp[["customer_id", "experiment_group"]].merge(user_night, on="customer_id", how="left")
    exp_m["night_orders"] = exp_m["night_orders"].fillna(0)
    rates = exp_m.groupby("experiment_group")["night_orders"].mean()
    t_rate = float(rates["free_delivery"])
    c_rate = float(rates["control"])
    q12_lift = round(100.0 * (t_rate - c_rate) / c_rate, 4) if c_rate > 0 else None

    return {
        "Q1": q1,
        "Q2": q2,
        "Q3_night_share_pct": q3_share,
        "Q4_night_aov": q4_night,
        "Q4_day_aov": q4_day,
        "Q5_night_ontime_pct": q5_night,
        "Q5_day_ontime_pct": q5_day,
        "Q6_night_cm_per_order": q6_night,
        "Q6_day_cm_per_order": q6_day,
        "Q7": q7_df,
        "Q8_night_repeat_pct": q8_repeat_pct,
        "Q9_night_refund_pct": q9_night,
        "Q9_day_refund_pct": q9_day,
        "Q10_dups_removed": int(q10_dups_removed),
        "Q11_raw_utc_rows": int(q11_raw_utc_rows),
        "Q12_treat_rate": round(t_rate, 6),
        "Q12_ctrl_rate": round(c_rate, 6),
        "Q12_pct_lift": q12_lift,
    }


def compute_python_business_questions(
    processed_dir: Path = PROCESSED_DATA_DIR,
    raw_dir: Path = RAW_DATA_DIR,
    audit_dir: Path = AUDIT_DATA_DIR,
) -> dict[str, Any]:
    """Load cleaned CSVs and raw-audit counts once and compute all 12 answers in Python."""
    usecols = [
        "order_id",
        "customer_id",
        "store_id",
        "city",
        "order_date_ist",
        "hour_ist",
        "is_night",
        "since_launch",
        "is_refunded",
        "gmv",
        "discount",
        "delivery_fee",
        "refunded_gmv",
        "promised_minutes",
        "delivered_minutes",
    ]
    delivered = pd.read_csv(processed_dir / "orders_delivered_clean.csv", usecols=usecols)
    stores = pd.read_csv(processed_dir / "stores_clean.csv")
    rider_cost = pd.read_csv(processed_dir / "cost_rider_by_hour_clean.csv")
    exp = pd.read_csv(processed_dir / "experiment_assignment_clean.csv", usecols=["customer_id", "experiment_group"])
    with open(raw_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
        cs = json.load(f)

    # Read Q10 & Q11 directly from the raw-data cleaning audit log
    audit = pd.read_csv(audit_dir / "data_quality_audit.csv", usecols=["issue_category"])
    vc = audit["issue_category"].value_counts()
    q10 = int(vc.get("duplicate_order_exact", 0) + vc.get("duplicate_order_cross_system", 0))
    q11 = int(vc.get("utc_timestamp_conversion", 0))

    return compute_metrics_from_frames(delivered, stores, rider_cost, exp, cs, q10, q11)


def build_comparison_table(
    sql_res: dict[str, pd.DataFrame], py_res: dict[str, Any]
) -> pd.DataFrame:
    """Build an explicit SQL vs Python comparison table across all 12 questions."""

    def _dp(df: pd.DataFrame, col: str, dp: str) -> float:
        return float(df.loc[df["daypart"] == dp, col].iloc[0])

    def _city_sql(city: str) -> float:
        return float(sql_res["Q2"].loc[sql_res["Q2"]["city"] == city, "net_gmv"].iloc[0])

    def _city_py(city: str) -> float:
        return float(py_res["Q2"].loc[py_res["Q2"]["city"] == city, "net_gmv"].iloc[0])

    rows = [
        ("Q1", "Cleaned delivered orders (16 weeks)", int(sql_res["Q1"].iloc[0, 0]), py_res["Q1"], 0.0),
        ("Q2a", "Net GMV - Bengaluru (Rank 1)", _city_sql("Bengaluru"), _city_py("Bengaluru"), 0.01),
        ("Q2b", "Net GMV - Mumbai (Rank 2)", _city_sql("Mumbai"), _city_py("Mumbai"), 0.01),
        ("Q2c", "Net GMV - Gurugram (Rank 3)", _city_sql("Gurugram"), _city_py("Gurugram"), 0.01),
        ("Q2d", "Net GMV - Hyderabad (Rank 4)", _city_sql("Hyderabad"), _city_py("Hyderabad"), 0.01),
        ("Q3", "Night-order share % (since launch)", float(sql_res["Q3"]["night_share_pct"].iloc[0]), py_res["Q3_night_share_pct"], 1e-4),
        ("Q4a", "AOV GMV - Night (since launch)", _dp(sql_res["Q4"], "avg_order_value_gmv", "Night"), py_res["Q4_night_aov"], 0.01),
        ("Q4b", "AOV GMV - Day (since launch)", _dp(sql_res["Q4"], "avg_order_value_gmv", "Day"), py_res["Q4_day_aov"], 0.01),
        ("Q5a", "On-time % - Night (since launch)", _dp(sql_res["Q5"], "on_time_pct", "Night"), py_res["Q5_night_ontime_pct"], 1e-4),
        ("Q5b", "On-time % - Day (since launch)", _dp(sql_res["Q5"], "on_time_pct", "Day"), py_res["Q5_day_ontime_pct"], 1e-4),
        ("Q6a", "CM per order - Night (since launch)", _dp(sql_res["Q6"], "contribution_margin_per_order", "Night"), py_res["Q6_night_cm_per_order"], 0.01),
        ("Q6b", "CM per order - Day (since launch)", _dp(sql_res["Q6"], "contribution_margin_per_order", "Day"), py_res["Q6_day_cm_per_order"], 0.01),
        ("Q7a", "Worst city by night CM/order", str(sql_res["Q7"].iloc[0]["city"]), str(py_res["Q7"].iloc[0]["city"]), 0.0),
        ("Q7b", "Worst city night CM/order (INR)", float(sql_res["Q7"].iloc[0]["cm_per_night_order"]), float(py_res["Q7"].iloc[0]["cm_per_night_order"]), 0.01),
        ("Q8", "Night repeat rate % (since launch)", float(sql_res["Q8"]["night_repeat_rate_pct"].iloc[0]), py_res["Q8_night_repeat_pct"], 1e-4),
        ("Q9a", "Refund rate % - Night (since launch)", _dp(sql_res["Q9"], "refund_rate_pct", "Night"), py_res["Q9_night_refund_pct"], 1e-4),
        ("Q9b", "Refund rate % - Day (since launch)", _dp(sql_res["Q9"], "refund_rate_pct", "Day"), py_res["Q9_day_refund_pct"], 1e-4),
        ("Q10", "Duplicate raw order rows removed", int(sql_res["Q10"].iloc[0, 0]), py_res["Q10_dups_removed"], 0.0),
        ("Q11", "Raw UTC timestamp rows", int(sql_res["Q11"].iloc[0, 0]), py_res["Q11_raw_utc_rows"], 0.0),
        ("Q12a", "Free-delivery night orders / user", float(sql_res["Q12"]["free_delivery_orders_per_user"].iloc[0]), py_res["Q12_treat_rate"], 1e-6),
        ("Q12b", "Control night orders / user", float(sql_res["Q12"]["control_orders_per_user"].iloc[0]), py_res["Q12_ctrl_rate"], 1e-6),
        ("Q12c", "Experiment % lift", float(sql_res["Q12"]["pct_lift"].iloc[0]), py_res["Q12_pct_lift"], 1e-4),
    ]

    records = []
    for qid, label, s_val, p_val, tol in rows:
        if isinstance(s_val, (int, float)) and isinstance(p_val, (int, float)):
            diff = round(abs(float(s_val) - float(p_val)), 8)
            passed = diff <= tol
        else:
            diff = 0.0 if s_val == p_val else 1.0
            passed = s_val == p_val
        records.append(
            {
                "question": qid,
                "metric": label,
                "sql_result": s_val,
                "python_result": p_val,
                "difference": diff,
                "status": "PASS" if passed else "FAIL",
            }
        )
    return pd.DataFrame(records)


def cross_validate_sql_vs_python(
    sql_res: dict[str, pd.DataFrame] | None = None,
    py_res: dict[str, Any] | None = None,
) -> dict[str, bool]:
    """Compare SQLite results against independent Python calculations (reuses pre-loaded dicts)."""
    if sql_res is None:
        sql_res = run_sql_business_questions()
    if py_res is None:
        py_res = compute_python_business_questions()

    comp = build_comparison_table(sql_res, py_res)
    return {row["question"]: (row["status"] == "PASS") for _, row in comp.iterrows()}


if __name__ == "__main__":
    t0 = time.perf_counter()
    sql_res = run_sql_business_questions()
    t_sql = time.perf_counter() - t0

    t1 = time.perf_counter()
    py_res = compute_python_business_questions()
    t_py = time.perf_counter() - t1

    for qname, df in sql_res.items():
        print(f"\n=== {qname} ===")
        print(df.to_string(index=False))

    comp = build_comparison_table(sql_res, py_res)
    print("\n=== SQL vs PYTHON SIDE-BY-SIDE VALIDATION ===")
    print(comp.to_string(index=False))
    print(f"\nTimings: SQL={t_sql:.2f}s | Python={t_py:.2f}s | Total={t_sql + t_py:.2f}s")

    if (comp["status"] != "PASS").any():
        raise SystemExit("SQL vs Python cross-validation FAILED!")
    print(f"All {len(comp)} SQL vs Python comparisons PASSED.")
