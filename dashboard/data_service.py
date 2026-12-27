"""Modular analytical data service backing the Zippto Night Owl Streamlit dashboard.

All numbers derive dynamically from the verified processed datasets and SQLite DB
(zero hardcoded business metrics), supporting live filtering by City, Hour Band,
Week, and Experiment Group.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import LAUNCH_DATE_IST, PROCESSED_DATA_DIR, RAW_DATA_DIR

HOUR_BAND_NIGHT = "00:00-03:59 Night"
HOUR_BAND_EARLY_DAY = "04:00-05:59 Early Day"
HOUR_BAND_CORE_DAY = "06:00-21:59 Core Day"
HOUR_BAND_SHOULDER = "22:00-23:59 Late Shoulder"
ALL_HOUR_BANDS = [HOUR_BAND_NIGHT, HOUR_BAND_EARLY_DAY, HOUR_BAND_CORE_DAY, HOUR_BAND_SHOULDER]


def assign_hour_band(hour_series: pd.Series) -> pd.Series:
    return np.select(
        [
            hour_series.between(0, 3),
            hour_series.between(4, 5),
            hour_series.between(6, 21),
        ],
        [
            HOUR_BAND_NIGHT,
            HOUR_BAND_EARLY_DAY,
            HOUR_BAND_CORE_DAY,
        ],
        default=HOUR_BAND_SHOULDER,
    )


def load_dashboard_bundle(
    processed_dir: Path = PROCESSED_DATA_DIR,
    raw_dir: Path = RAW_DATA_DIR,
) -> dict[str, Any]:
    """Load enriched analytical tables once (cached by Streamlit)."""
    usecols = [
        "order_id",
        "customer_id",
        "store_id",
        "rider_id",
        "city",
        "order_date_ist",
        "hour_ist",
        "is_night",
        "since_launch",
        "week_num",
        "gmv",
        "discount",
        "delivery_fee",
        "promo_code",
        "promised_minutes",
        "delivered_minutes",
        "refunded_gmv",
        "is_refunded",
        "on_time",
    ]
    orders = pd.read_csv(processed_dir / "orders_delivered_clean.csv", usecols=usecols)
    customers = pd.read_csv(processed_dir / "customers_clean.csv")
    stores = pd.read_csv(processed_dir / "stores_clean.csv")
    exp = pd.read_csv(processed_dir / "experiment_assignment_clean.csv")
    rider_cost = pd.read_csv(processed_dir / "cost_rider_by_hour_clean.csv")
    with open(raw_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    for bcol in ["is_night", "since_launch", "is_refunded", "on_time"]:
        orders[bcol] = orders[bcol].astype(bool)

    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    store_cost_night = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    orders = orders.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")
    orders = orders.merge(rider_cost, left_on="hour_ist", right_on="hour", how="left")
    orders["hour_band"] = assign_hour_band(orders["hour_ist"])
    orders["net_gmv"] = orders["gmv"] - orders["refunded_gmv"]
    orders["goods_margin"] = gm_rate * (orders["gmv"] - orders["discount"])
    orders["net_revenue"] = orders["goods_margin"] + orders["delivery_fee"]
    orders["packaging_cost"] = pkg_cost
    orders["rider_cost"] = orders["rider_cost_per_order"]
    orders["var_cm"] = orders["net_revenue"] - orders["rider_cost"] - orders["packaging_cost"]

    # Complete store-night grid with week_num for accurate dynamic week/city filtering
    dataset_start = pd.Timestamp("2026-08-03")
    all_nights = pd.date_range(pd.Timestamp(LAUNCH_DATE_IST[:10]), pd.Timestamp(orders["order_date_ist"].max()), freq="D")
    cal_df = pd.DataFrame(
        {
            "night_date_ist": all_nights.strftime("%Y-%m-%d"),
            "week_num": ((all_nights - dataset_start).days // 7) + 1,
        }
    )
    night_stores = stores[stores["night_enabled"].astype(bool)][["store_id", "city"]].copy()
    grid = night_stores.assign(_k=1).merge(cal_df.assign(_k=1), on="_k").drop(columns=["_k"])

    night_cnt = (
        orders[orders["since_launch"] & orders["is_night"]]
        .groupby(["store_id", "order_date_ist"], as_index=False)["order_id"]
        .nunique()
        .rename(columns={"order_date_ist": "night_date_ist", "order_id": "night_order_count"})
    )
    grid = grid.merge(night_cnt, on=["store_id", "night_date_ist"], how="left")
    grid["night_order_count"] = grid["night_order_count"].fillna(0).astype(int)
    grid["store_night_cost"] = store_cost_night

    return {
        "orders": orders,
        "customers": customers,
        "stores": stores,
        "experiment": exp,
        "rider_cost": rider_cost,
        "cost_sheet": cost_sheet,
        "store_night_grid": grid,
    }


def filter_dashboard_data(
    bundle: dict[str, Any],
    cities: list[str] | None = None,
    hour_bands: list[str] | None = None,
    weeks: tuple[int, int] | list[int] | None = None,
    exp_groups: list[str] | None = None,
) -> dict[str, Any]:
    """Filter orders & applicable store-night fixed costs consistently."""
    orders = bundle["orders"]
    grid = bundle["store_night_grid"]

    all_cities = sorted(bundle["stores"]["city"].unique().tolist())
    all_groups = ["free_delivery", "control"]

    sel_cities = cities if cities is not None else all_cities
    sel_bands = hour_bands if hour_bands is not None else ALL_HOUR_BANDS
    sel_groups = exp_groups if exp_groups is not None else all_groups

    if weeks is None:
        wk_set = set(range(1, 17))
    elif isinstance(weeks, tuple) and len(weeks) == 2:
        wk_set = set(range(int(weeks[0]), int(weeks[1]) + 1))
    else:
        wk_set = {int(w) for w in weeks}

    mask = (
        orders["city"].isin(sel_cities)
        & orders["hour_band"].isin(sel_bands)
        & orders["week_num"].isin(wk_set)
        & orders["experiment_group"].isin(sel_groups)
    )
    df = orders.loc[mask].copy()

    # Applicable fixed night store cost for selected cities & weeks (if Night band is included)
    if HOUR_BAND_NIGHT in sel_bands:
        g_sub = grid[grid["city"].isin(sel_cities) & grid["week_num"].isin(wk_set)].copy()
        # If filtering to a subset of experiment arms, allocate fixed store cost proportionally
        # to the selected arm(s)' share of night orders in the selected cities & weeks
        if set(sel_groups) != set(all_groups):
            tot_night_pool = len(
                orders[
                    orders["is_night"]
                    & orders["city"].isin(sel_cities)
                    & orders["week_num"].isin(wk_set)
                ]
            )
            sel_night_pool = int(df["is_night"].sum())
            arm_share = (sel_night_pool / tot_night_pool) if tot_night_pool > 0 else 0.5
        else:
            arm_share = 1.0
        g_sub["allocated_cost"] = g_sub["store_night_cost"] * arm_share
    else:
        g_sub = grid.iloc[0:0].copy()
        g_sub["allocated_cost"] = 0.0
        arm_share = 0.0

    return {
        "orders": df,
        "store_night_grid": g_sub,
        "arm_share": arm_share,
        "selected_cities": sel_cities,
        "selected_hour_bands": sel_bands,
        "selected_weeks": sorted(wk_set),
        "selected_exp_groups": sel_groups,
    }


def compute_kpis(filtered: dict[str, Any]) -> dict[str, Any]:
    """Compute core executive & unit-economics KPIs on any filtered slice."""
    df = filtered["orders"]
    g_sub = filtered["store_night_grid"]

    n_orders = len(df)
    night_df = df[df["is_night"]]
    day_df = df[~df["is_night"]]

    gross_gmv = float(df["gmv"].sum())
    refunded_gmv = float(df["refunded_gmv"].sum())
    net_gmv = gross_gmv - refunded_gmv
    discounts = float(df["discount"].sum())
    delivery_fees = float(df["delivery_fee"].sum())
    net_revenue = float(df["net_revenue"].sum())
    rider_cost = float(df["rider_cost"].sum())
    packaging_cost = float(df["packaging_cost"].sum())
    var_cm = float(df["var_cm"].sum())
    night_store_cost = float(g_sub["allocated_cost"].sum()) if len(g_sub) else 0.0
    total_cm = var_cm - night_store_cost

    # Night repeat rate within slice
    if len(night_df) > 0:
        c_cnt = night_df.groupby("customer_id")["order_id"].nunique()
        night_cust_1plus = int(len(c_cnt))
        night_cust_2plus = int((c_cnt >= 2).sum())
        night_repeat_pct = 100.0 * night_cust_2plus / night_cust_1plus
    else:
        night_cust_1plus = 0
        night_cust_2plus = 0
        night_repeat_pct = 0.0

    night_var_cm = float(night_df["var_cm"].sum())
    night_total_cm = night_var_cm - night_store_cost
    day_total_cm = float(day_df["var_cm"].sum())

    return {
        "total_orders": n_orders,
        "night_orders": len(night_df),
        "day_orders": len(day_df),
        "night_share_pct": (100.0 * len(night_df) / n_orders) if n_orders else 0.0,
        "gross_gmv": gross_gmv,
        "refunded_gmv": refunded_gmv,
        "net_gmv": net_gmv,
        "discounts": discounts,
        "delivery_fees": delivery_fees,
        "net_revenue": net_revenue,
        "rider_cost": rider_cost,
        "packaging_cost": packaging_cost,
        "var_cm": var_cm,
        "night_store_cost": night_store_cost,
        "store_nights": len(g_sub),
        "zero_order_store_nights": int((g_sub["night_order_count"] == 0).sum()) if len(g_sub) else 0,
        "total_cm": total_cm,
        "aov": (gross_gmv / n_orders) if n_orders else 0.0,
        "night_aov": float(night_df["gmv"].mean()) if len(night_df) else 0.0,
        "day_aov": float(day_df["gmv"].mean()) if len(day_df) else 0.0,
        "cm_per_order": (total_cm / n_orders) if n_orders else 0.0,
        "night_cm_per_order": (night_total_cm / len(night_df)) if len(night_df) else 0.0,
        "day_cm_per_order": (day_total_cm / len(day_df)) if len(day_df) else 0.0,
        "on_time_pct": (100.0 * float(df["on_time"].mean())) if n_orders else 0.0,
        "night_on_time_pct": (100.0 * float(night_df["on_time"].mean())) if len(night_df) else 0.0,
        "day_on_time_pct": (100.0 * float(day_df["on_time"].mean())) if len(day_df) else 0.0,
        "refund_rate_pct": (100.0 * refunded_gmv / gross_gmv) if gross_gmv > 0 else 0.0,
        "night_refund_rate_pct": (100.0 * float(night_df["refunded_gmv"].sum() / night_df["gmv"].sum()))
        if len(night_df) and night_df["gmv"].sum() > 0 else 0.0,
        "day_refund_rate_pct": (100.0 * float(day_df["refunded_gmv"].sum() / day_df["gmv"].sum()))
        if len(day_df) and day_df["gmv"].sum() > 0 else 0.0,
        "night_customers_1plus": night_cust_1plus,
        "night_customers_2plus": night_cust_2plus,
        "night_repeat_pct": night_repeat_pct,
    }
