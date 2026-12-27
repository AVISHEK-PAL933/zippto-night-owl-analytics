"""Phase 4: Unit economics and contribution margin analysis & validation."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.business_metrics import _load_sql_statements
from src.config import DB_PATH, LAUNCH_DATE_IST, PROCESSED_DATA_DIR, RAW_DATA_DIR, SQL_DIR


def run_sql_unit_economics(
    db_path: Path = DB_PATH,
    sql_path: Path = SQL_DIR / "03_unit_economics.sql",
) -> dict[str, pd.DataFrame]:
    """Execute all 5 unit-economics SQL queries from sql/03_unit_economics.sql."""
    stmts = _load_sql_statements(sql_path)
    if len(stmts) != 5:
        raise ValueError(f"Expected 5 SQL statements in {sql_path}, found {len(stmts)}.")
    names = ["daypart", "city_daypart", "hour_band", "hourly", "store_night"]
    results: dict[str, pd.DataFrame] = {}
    with sqlite3.connect(db_path) as conn:
        for name, stmt in zip(names, stmts):
            results[name] = pd.read_sql_query(stmt, conn)
    return results


def compute_python_unit_economics(
    processed_dir: Path = PROCESSED_DATA_DIR,
    raw_dir: Path = RAW_DATA_DIR,
) -> dict[str, Any]:
    """Independently compute Phase 4 unit economics in Python and validate all joins/totals."""
    usecols = [
        "order_id",
        "store_id",
        "city",
        "order_date_ist",
        "hour_ist",
        "is_night",
        "since_launch",
        "gmv",
        "discount",
        "delivery_fee",
        "refunded_gmv",
    ]
    delivered = pd.read_csv(processed_dir / "orders_delivered_clean.csv", usecols=usecols)
    stores = pd.read_csv(processed_dir / "stores_clean.csv")
    rider_cost = pd.read_csv(processed_dir / "cost_rider_by_hour_clean.csv")
    with open(raw_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
        cs = json.load(f)

    gm_rate = float(cs["gross_margin_on_goods"])
    pkg_cost = float(cs["packaging_cost_per_order"])
    store_cost_night = float(cs["night_store_cost_per_store_per_night_inr"])

    for c in ["is_night", "since_launch"]:
        delivered[c] = delivered[c].astype(bool)

    sl = delivered[delivered["since_launch"]].copy()
    pre_join_len = len(sl)

    # Cost join validation (1:1 by hour_ist)
    sl = sl.merge(rider_cost, left_on="hour_ist", right_on="hour", how="left", validate="many_to_one")
    missing_rider_costs = int(sl["rider_cost_per_order"].isna().sum())
    dup_join_rows = len(sl) - pre_join_len

    # Revenue & variable cost per order
    sl["goods_margin"] = gm_rate * (sl["gmv"] - sl["discount"])
    sl["net_revenue"] = sl["goods_margin"] + sl["delivery_fee"]
    sl["packaging_cost"] = pkg_cost
    sl["var_cm"] = sl["net_revenue"] - sl["rider_cost_per_order"] - sl["packaging_cost"]

    # Complete store-night grid (ALL night-enabled stores x ALL post-launch nights)
    all_dates = pd.date_range(
        pd.Timestamp(LAUNCH_DATE_IST[:10]),
        pd.Timestamp(sl["order_date_ist"].max()),
        freq="D",
    ).strftime("%Y-%m-%d")

    night_stores = stores[stores["night_enabled"].astype(bool)][["store_id", "city"]].copy()
    grid = night_stores.assign(_k=1).merge(
        pd.DataFrame({"night_date_ist": all_dates, "_k": 1}), on="_k"
    ).drop(columns=["_k"])

    night_counts = (
        sl[sl["is_night"]]
        .groupby(["store_id", "order_date_ist"], as_index=False)["order_id"]
        .nunique()
        .rename(columns={"order_date_ist": "night_date_ist", "order_id": "night_order_count"})
    )
    grid = grid.merge(night_counts, on=["store_id", "night_date_ist"], how="left")
    grid["night_order_count"] = grid["night_order_count"].fillna(0).astype(int)
    grid["store_night_cost"] = store_cost_night

    zero_order_store_nights = int((grid["night_order_count"] == 0).sum())
    total_store_nights = len(grid)
    total_night_store_cost = float(grid["store_night_cost"].sum())

    # Daypart breakdown
    night_df = sl[sl["is_night"]]
    day_df = sl[~sl["is_night"]]

    night_total_cm = float(night_df["var_cm"].sum() - total_night_store_cost)
    day_total_cm = float(day_df["var_cm"].sum())

    # Break-even orders per store-night at current variable CM per night order
    night_var_cm_per_order = float(night_df["var_cm"].mean())
    breakeven_orders_per_store_night = store_cost_night / night_var_cm_per_order if night_var_cm_per_order > 0 else np.nan
    actual_orders_per_store_night = len(night_df) / total_store_nights

    # City-level night & day CM
    city_night_store = grid.groupby("city", as_index=False).agg(
        store_nights=("store_night_cost", "count"),
        zero_order_store_nights=("night_order_count", lambda s: int((s == 0).sum())),
        night_store_cost=("store_night_cost", "sum"),
    )

    city_night = (
        night_df.groupby("city", as_index=False)
        .agg(
            orders=("order_id", "nunique"),
            gross_gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            refunded_gmv=("refunded_gmv", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost_per_order", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            var_cm=("var_cm", "sum"),
        )
        .merge(city_night_store, on="city", how="outer")
    )
    city_night["total_cm"] = city_night["var_cm"] - city_night["night_store_cost"]
    city_night["cm_per_order"] = (city_night["total_cm"] / city_night["orders"]).round(2)
    city_night["var_cm_per_order"] = (city_night["var_cm"] / city_night["orders"]).round(2)
    city_night["orders_per_store_night"] = (city_night["orders"] / city_night["store_nights"]).round(2)
    city_night["breakeven_orders_per_store_night"] = (
        store_cost_night / (city_night["var_cm"] / city_night["orders"])
    ).round(2)

    return {
        "validations": {
            "missing_rider_costs_zero": missing_rider_costs == 0,
            "no_duplicate_cost_joins": dup_join_rows == 0,
            "store_nights_match_expected": total_store_nights == 16 * 56,
            "zero_order_store_nights_checked": zero_order_store_nights == 0,
            "city_night_cm_reconciles": abs(city_night["total_cm"].sum() - night_total_cm) < 0.05,
        },
        "summary": {
            "night_orders": len(night_df),
            "day_orders": len(day_df),
            "total_store_nights": total_store_nights,
            "zero_order_store_nights": zero_order_store_nights,
            "total_night_store_cost": round(total_night_store_cost, 2),
            "night_var_cm_per_order": round(night_var_cm_per_order, 2),
            "night_store_cost_per_order": round(total_night_store_cost / len(night_df), 2),
            "night_cm_per_order": round(night_total_cm / len(night_df), 2),
            "night_total_cm": round(night_total_cm, 2),
            "day_cm_per_order": round(day_total_cm / len(day_df), 2),
            "day_total_cm": round(day_total_cm, 2),
            "actual_orders_per_store_night": round(actual_orders_per_store_night, 2),
            "breakeven_orders_per_store_night": round(breakeven_orders_per_store_night, 2),
            "night_cm_after_margin_refund": round(
                (night_total_cm - gm_rate * night_df["refunded_gmv"].sum()) / len(night_df), 2
            ),
            "night_cm_after_full_refund": round(
                (night_total_cm - night_df["refunded_gmv"].sum()) / len(night_df), 2
            ),
            "day_cm_after_margin_refund": round(
                (day_total_cm - gm_rate * day_df["refunded_gmv"].sum()) / len(day_df), 2
            ),
            "day_cm_after_full_refund": round(
                (day_total_cm - day_df["refunded_gmv"].sum()) / len(day_df), 2
            ),
        },
        "city_night": city_night.sort_values("cm_per_order"),
        "store_night_grid": grid,
    }


def validate_unit_economics_sql_vs_python() -> dict[str, bool]:
    """Cross-validate SQLite unit economics outputs against Python."""
    sql_res = run_sql_unit_economics()
    py_res = compute_python_unit_economics()

    dp = sql_res["daypart"].set_index("daypart")
    hb = sql_res["hour_band"]
    hr = sql_res["hourly"]
    st = sql_res["store_night"]

    checks = dict(py_res["validations"])
    checks.update(
        {
            "sql_py_night_cm_per_order": abs(float(dp.loc["Night", "cm_per_order"]) - py_res["summary"]["night_cm_per_order"]) < 0.02,
            "sql_py_day_cm_per_order": abs(float(dp.loc["Day", "cm_per_order"]) - py_res["summary"]["day_cm_per_order"]) < 0.02,
            "sql_py_night_total_cm": abs(float(dp.loc["Night", "total_cm"]) - py_res["summary"]["night_total_cm"]) < 0.50,
            "sql_py_day_total_cm": abs(float(dp.loc["Day", "total_cm"]) - py_res["summary"]["day_total_cm"]) < 0.50,
            "hour_band_total_cm_reconciles": abs(
                float(hb["total_cm"].sum()) - (py_res["summary"]["night_total_cm"] + py_res["summary"]["day_total_cm"])
            ) < 1.0,
            "hourly_orders_reconcile": int(hr["orders"].sum()) == py_res["summary"]["night_orders"] + py_res["summary"]["day_orders"],
            "store_night_total_cm_reconciles": abs(float(st["total_cm"].sum()) - py_res["summary"]["night_total_cm"]) < 0.50,
            "store_night_store_count_16": len(st) == 16,
        }
    )
    return checks


if __name__ == "__main__":
    sql_res = run_sql_unit_economics()
    for name, df in sql_res.items():
        print(f"\n=== SQL UNIT ECONOMICS: {name.upper()} ===")
        print(df.to_string(index=False))

    py_res = compute_python_unit_economics()
    print("\n=== PYTHON UNIT ECONOMICS SUMMARY ===")
    for k, v in py_res["summary"].items():
        print(f"  {k:36s}: {v}")

    print("\n=== CITY NIGHT BREAK-EVEN ANALYSIS ===")
    print(
        py_res["city_night"][
            ["city", "orders", "store_nights", "orders_per_store_night", "var_cm_per_order", "breakeven_orders_per_store_night", "cm_per_order"]
        ].to_string(index=False)
    )

    print("\n=== UNIT ECONOMICS VALIDATIONS ===")
    checks = validate_unit_economics_sql_vs_python()
    for k, v in checks.items():
        print(f"[{'PASS' if v else 'FAIL'}] {k}")
    if not all(checks.values()):
        raise SystemExit("Unit economics validation FAILED!")
    print(f"\nAll {len(checks)} unit economics checks PASSED.")
