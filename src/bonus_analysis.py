"""Phase 8 Bonus Analyses:
- Bonus A: Observational comparison of daytime ordering behaviour (04:00-23:59 IST)
           between post-launch night adopters and non-night customers across consistent
           post-launch (Weeks 9-16) and pre-launch (Weeks 1-8) windows.
- Bonus B: Four-week daily night demand forecast anchored at the dataset's final observed
           date (2026-11-22 -> forecast 2026-11-23..2026-12-20, Weeks 17-20), evaluated
           on an identical 14-night holdout (Weeks 15-16) via MAE, WAPE, and empirical PI coverage.
- Bonus C: Safe 'Ask the Data' predefined, validated read-only SQLite query catalog
           covering all 12 audited business questions with empty/unrecognized input validation,
           database error handling, thousand-separator formatting, and zero arbitrary SQL execution.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from src.config import DB_PATH, PROCESSED_DATA_DIR


# ============================================================================
# BONUS A: Observational Daytime Behaviour of Night Customers
# ============================================================================
def analyze_daytime_behaviour_of_night_customers(
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> dict[str, Any]:
    """Observational cohort comparison of daytime ordering (04:00-23:59 IST) across all 42,000
    registered customers grouped by post-launch night adoption (>=1 vs 0 night orders).
    """
    customers = pd.read_csv(processed_dir / "customers_clean.csv", usecols=["customer_id", "city"])
    delivered = pd.read_csv(
        processed_dir / "orders_delivered_clean.csv",
        usecols=["order_id", "customer_id", "is_night", "since_launch", "gmv"],
    )
    delivered["is_night"] = delivered["is_night"].astype(bool)
    delivered["since_launch"] = delivered["since_launch"].astype(bool)

    night_post = delivered[delivered["since_launch"] & delivered["is_night"]]
    day_post = delivered[delivered["since_launch"] & (~delivered["is_night"])]
    day_pre = delivered[~delivered["since_launch"]]  # 100% daytime pre-launch

    night_u = night_post.groupby("customer_id", as_index=False).agg(night_orders=("order_id", "nunique"))
    day_post_u = day_post.groupby("customer_id", as_index=False).agg(
        post_day_orders=("order_id", "nunique"), post_day_gmv=("gmv", "sum")
    )
    day_pre_u = day_pre.groupby("customer_id", as_index=False).agg(
        pre_day_orders=("order_id", "nunique"), pre_day_gmv=("gmv", "sum")
    )

    df = (
        customers.merge(night_u, on="customer_id", how="left")
        .merge(day_post_u, on="customer_id", how="left")
        .merge(day_pre_u, on="customer_id", how="left")
        .fillna(0.0)
    )
    df["cohort"] = np.where(
        df["night_orders"] >= 1,
        "Night Adopter Cohort (>=1 Post-Launch Night Order)",
        "Non-Night Cohort (0 Post-Launch Night Orders)",
    )
    df["post_day_active"] = (df["post_day_orders"] >= 1).astype(int)
    df["day_order_delta_post_minus_pre"] = df["post_day_orders"] - df["pre_day_orders"]

    summary_rows = []
    for cohort, grp in df.groupby("cohort"):
        active_day = grp[grp["post_day_orders"] >= 1]
        summary_rows.append(
            {
                "cohort": cohort,
                "customers": len(grp),
                "post_launch_night_orders_per_customer": round(float(grp["night_orders"].mean()), 3),
                "pre_launch_day_orders_per_customer": round(float(grp["pre_day_orders"].mean()), 3),
                "pre_launch_day_gmv_per_customer": round(float(grp["pre_day_gmv"].mean()), 2),
                "post_launch_day_orders_per_customer": round(float(grp["post_day_orders"].mean()), 3),
                "post_launch_day_gmv_per_customer": round(float(grp["post_day_gmv"].mean()), 2),
                "post_launch_day_active_pct": round(100.0 * float(grp["post_day_active"].mean()), 2),
                "post_launch_day_repeat_2plus_among_active_pct": round(
                    100.0 * float((active_day["post_day_orders"] >= 2).mean()), 2
                )
                if len(active_day)
                else 0.0,
                "mean_day_order_change_post_minus_pre": round(float(grp["day_order_delta_post_minus_pre"].mean()), 4),
            }
        )
    summary_df = pd.DataFrame(summary_rows)

    g_night = df[df["night_orders"] >= 1]
    g_non = df[df["night_orders"] == 0]
    t_post, p_post = stats.ttest_ind(g_night["post_day_orders"], g_non["post_day_orders"], equal_var=False)
    t_pre, p_pre = stats.ttest_ind(g_night["pre_day_orders"], g_non["pre_day_orders"], equal_var=False)
    t_did, p_did = stats.ttest_ind(
        g_night["day_order_delta_post_minus_pre"], g_non["day_order_delta_post_minus_pre"], equal_var=False
    )

    return {
        "cohort_table": summary_df,
        "night_orders_per_adopter": round(float(g_night["night_orders"].mean()), 4),
        "tests": {
            "post_day_orders_welch_t": round(float(t_post), 4),
            "post_day_orders_p_value": float(p_post),
            "pre_day_orders_welch_t": round(float(t_pre), 4),
            "pre_day_orders_p_value": float(p_pre),
            "diff_in_diff_day_orders_t": round(float(t_did), 4),
            "diff_in_diff_day_orders_p_value": float(p_did),
        },
    }


# ============================================================================
# BONUS B: Four-Week Daily Night Demand Forecast
# ============================================================================
def _mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.mean(np.abs(y_true - y_pred)))


def _wape_pct(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(100.0 * np.sum(np.abs(y_true - y_pred)) / np.sum(np.abs(y_true)))


def _fit_ols_trend_dow(df_train: pd.DataFrame, df_eval: pd.DataFrame) -> np.ndarray:
    """Fit OLS with linear time index + day-of-week one-hot indicators via lstsq."""

    def _design(d: pd.DataFrame) -> np.ndarray:
        t = d["t_idx"].values.astype(float)[:, None]
        dow = d["dow"].values.astype(int)
        oh = np.column_stack([(dow == k).astype(float) for k in range(1, 7)])
        return np.column_stack([np.ones(len(d)), t, oh])

    X_tr = _design(df_train)
    y_tr = df_train["night_orders"].values.astype(float)
    beta, _, _, _ = np.linalg.lstsq(X_tr, y_tr, rcond=None)
    return _design(df_eval) @ beta


def forecast_night_demand_4_weeks(
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> dict[str, Any]:
    """Build and backtest a 4-week daily night-order forecast anchored at the dataset's
    final observed date (2026-11-22 -> 2026-11-23..2026-12-20, Weeks 17-20).
    """
    delivered = pd.read_csv(
        processed_dir / "orders_delivered_clean.csv",
        usecols=["order_id", "order_date_ist", "is_night", "since_launch"],
    )
    night_sl = delivered[delivered["since_launch"].astype(bool) & delivered["is_night"].astype(bool)]
    cutoff_date = str(night_sl["order_date_ist"].max())

    all_dates = pd.date_range("2026-09-28", cutoff_date, freq="D")
    daily = (
        night_sl.groupby("order_date_ist")["order_id"]
        .nunique()
        .reindex(all_dates.strftime("%Y-%m-%d"), fill_value=0)
        .rename("night_orders")
        .reset_index()
        .rename(columns={"index": "date", "order_date_ist": "date"})
    )
    daily["dt"] = pd.to_datetime(daily["date"])
    daily["t_idx"] = np.arange(len(daily))
    daily["dow"] = daily["dt"].dt.dayofweek
    daily["day_name"] = daily["dt"].dt.day_name()
    daily["is_weekend_morning"] = daily["dow"].isin([5, 6])

    dow_profile = (
        daily.groupby(["dow", "day_name"], as_index=False)["night_orders"]
        .agg(mean_orders="mean", std_orders="std", min_orders="min", max_orders="max")
        .sort_values("dow")
    )
    dow_profile["mean_orders"] = dow_profile["mean_orders"].round(2)
    dow_profile["std_orders"] = dow_profile["std_orders"].round(2)

    # Time-based split: first 42 nights (Weeks 9-14: 2026-09-28..2026-11-08) train,
    # final 14 nights (Weeks 15-16: 2026-11-09..2026-11-22) holdout validation
    train = daily.iloc[:42].copy()
    val = daily.iloc[42:].copy()
    y_val = val["night_orders"].values.astype(float)

    dow_means_tr = train.groupby("dow")["night_orders"].mean().to_dict()
    pred_baseline_dow = val["dow"].map(dow_means_tr).values.astype(float)
    pred_flat_ma7 = np.repeat(float(train["night_orders"].iloc[-7:].mean()), len(val))
    pred_ols = _fit_ols_trend_dow(train, val)

    metrics_df = pd.DataFrame(
        [
            {
                "model": "Flat 7-Day Moving Average (Trailing Steady-State)",
                "train_window": f"{train['date'].min()} to {train['date'].max()} (42d)",
                "holdout_window": f"{val['date'].min()} to {val['date'].max()} (14d)",
                "val_mae_orders": round(_mae(y_val, pred_flat_ma7), 2),
                "val_wape_pct": round(_wape_pct(y_val, pred_flat_ma7), 2),
            },
            {
                "model": "Day-of-Week Seasonal Mean (Full-Window Baseline)",
                "train_window": f"{train['date'].min()} to {train['date'].max()} (42d)",
                "holdout_window": f"{val['date'].min()} to {val['date'].max()} (14d)",
                "val_mae_orders": round(_mae(y_val, pred_baseline_dow), 2),
                "val_wape_pct": round(_wape_pct(y_val, pred_baseline_dow), 2),
            },
            {
                "model": "Linear Trend + Day-of-Week OLS (Alternative)",
                "train_window": f"{train['date'].min()} to {train['date'].max()} (42d)",
                "holdout_window": f"{val['date'].min()} to {val['date'].max()} (14d)",
                "val_mae_orders": round(_mae(y_val, pred_ols), 2),
                "val_wape_pct": round(_wape_pct(y_val, pred_ols), 2),
            },
        ]
    ).sort_values("val_wape_pct").reset_index(drop=True)

    val_out = val[["date", "day_name", "night_orders"]].copy()
    val_out["pred_flat_ma7"] = np.round(pred_flat_ma7, 1)
    val_out["pred_dow_baseline"] = np.round(pred_baseline_dow, 1)
    val_out["pred_trend_dow_ols"] = np.round(pred_ols, 1)

    # 28-night post-cutoff forecast (2026-11-23 .. 2026-12-20, Weeks 17-20)
    future_dates = pd.date_range(pd.Timestamp(cutoff_date) + pd.Timedelta(days=1), periods=28, freq="D")
    future = pd.DataFrame(
        {
            "date": future_dates.strftime("%Y-%m-%d"),
            "dt": future_dates,
            "t_idx": np.arange(len(daily), len(daily) + 28),
            "dow": future_dates.dayofweek,
            "day_name": future_dates.day_name(),
            "forecast_week": (np.arange(28) // 7) + 17,
        }
    )
    dow_means_full = daily.groupby("dow")["night_orders"].mean().to_dict()
    exact_ma7_full = float(daily["night_orders"].iloc[-7:].mean())
    raw_dow_full = future["dow"].map(dow_means_full).astype(float)
    raw_ols_full = pd.Series(_fit_ols_trend_dow(daily, future), index=future.index, dtype=float)

    future["forecast_ma7_raw"] = exact_ma7_full
    future["forecast_dow_raw"] = raw_dow_full
    future["forecast_ols_raw"] = raw_ols_full

    future["forecast_ma7"] = round(exact_ma7_full, 2)
    future["forecast_dow_baseline"] = raw_dow_full.round(2)
    future["forecast_trend_dow_ols"] = raw_ols_full.round(2)

    best_name = metrics_df.iloc[0]["model"]
    if "Moving Average" in best_name:
        best_raw_col, best_disp_col, best_val_pred = "forecast_ma7_raw", "forecast_ma7", pred_flat_ma7
    elif "OLS" in best_name:
        best_raw_col, best_disp_col, best_val_pred = "forecast_ols_raw", "forecast_trend_dow_ols", pred_ols
    else:
        best_raw_col, best_disp_col, best_val_pred = "forecast_dow_raw", "forecast_dow_baseline", pred_baseline_dow

    # Student-t (df=13) 95% out-of-sample residual prediction interval + empirical coverage check
    holdout_resids = y_val - best_val_pred
    resid_sd = float(np.std(holdout_resids, ddof=1))
    t_crit = float(stats.t.ppf(0.975, df=len(holdout_resids) - 1))
    holdout_cov_pct = float(
        100.0 * np.mean((y_val >= best_val_pred - t_crit * resid_sd) & (y_val <= best_val_pred + t_crit * resid_sd))
    )

    future["selected_forecast_raw"] = future[best_raw_col]
    future["selected_forecast"] = future[best_disp_col]
    future["pi_95_low"] = np.maximum(0.0, np.round(future["selected_forecast_raw"] - t_crit * resid_sd, 2))
    future["pi_95_high"] = np.round(future["selected_forecast_raw"] + t_crit * resid_sd, 2)

    # Aggregate unrounded daily predictions first, then round weekly totals (zero intermediate rounding drift)
    weekly_forecast = (
        future.groupby("forecast_week", as_index=False)
        .agg(
            start_date=("date", "min"),
            end_date=("date", "max"),
            forecast_ma7=("forecast_ma7_raw", lambda s: round(float(s.sum()), 2)),
            forecast_dow_baseline=("forecast_dow_raw", lambda s: round(float(s.sum()), 2)),
            forecast_trend_dow_ols=("forecast_ols_raw", lambda s: round(float(s.sum()), 2)),
            selected_forecast=("selected_forecast_raw", lambda s: round(float(s.sum()), 2)),
        )
    )

    return {
        "dataset_cutoff_date": cutoff_date,
        "forecast_horizon_label": f"{future['date'].min()} to {future['date'].max()} (4 Weeks post-cutoff)",
        "historical_daily": daily[["date", "day_name", "is_weekend_morning", "night_orders"]],
        "dow_profile": dow_profile,
        "validation_metrics": metrics_df,
        "validation_predictions": val_out,
        "selected_model": best_name,
        "pi_methodology": f"Out-of-sample holdout residual Student-t 95% interval (±{t_crit:.3f} × {resid_sd:.2f} = ±{t_crit * resid_sd:.1f} orders/night; empirical holdout coverage = {holdout_cov_pct:.1f}% [13/14 nights])",
        "holdout_pi_coverage_pct": round(holdout_cov_pct, 2),
        "future_daily_28d": future[
            [
                "date", "day_name", "forecast_week", "forecast_ma7",
                "forecast_dow_baseline", "forecast_trend_dow_ols",
                "selected_forecast", "pi_95_low", "pi_95_high",
            ]
        ],
        "future_weekly_4w": weekly_forecast,
    }


# ============================================================================
# BONUS C: Safe 'Ask the Data' Predefined Read-Only SQL Catalog (All 12 Questions)
# ============================================================================
PREDEFINED_ASK_QUERIES: dict[str, dict[str, Any]] = {
    "Q1: How many total delivered orders exist after cleaning (all 16 weeks)?": {
        "keywords": ["q1", "total delivered", "cleaned", "16 weeks", "how many delivered", "how many total", "316981"],
        "description": "Q1: Distinct valid non-test DELIVERED orders across all 16 weeks.",
        "sql": "SELECT COUNT(DISTINCT order_id) AS cleaned_delivered_orders FROM orders_delivered;",
    },
    "Q2: What is the Net GMV by city since launch (ranked)?": {
        "keywords": ["q2", "net gmv", "rank", "gmv by city", "city gmv", "city revenue"],
        "description": "Q2: Gross GMV, Refunded GMV, and Net GMV by city since 28 Sep 2026.",
        "sql": """
            SELECT RANK() OVER (ORDER BY SUM(gmv - refunded_gmv) DESC) AS city_rank,
                   city, COUNT(*) AS delivered_orders, ROUND(SUM(gmv), 2) AS gross_gmv_inr,
                   ROUND(SUM(refunded_gmv), 2) AS refunded_gmv_inr,
                   ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv_inr
            FROM orders_delivered WHERE since_launch = 1
            GROUP BY city ORDER BY city_rank;
        """,
    },
    "Q3: What share of orders since launch are night orders (%)?": {
        "keywords": ["q3", "night share", "share of orders", "percentage of night", "night order share"],
        "description": "Q3: Share of delivered orders since launch placed in 00:00-03:59 IST.",
        "sql": """
            SELECT SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
                   COUNT(*) AS total_since_launch_orders,
                   ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
            FROM orders_delivered WHERE since_launch = 1;
        """,
    },
    "Q4: What is the Average Order Value (GMV) for night vs day since launch?": {
        "keywords": ["q4", "average order value", "aov", "basket size"],
        "description": "Q4: Average GMV for Night (00:00-03:59 IST) vs Day (04:00-23:59 IST) orders since launch.",
        "sql": """
            SELECT CASE WHEN is_night = 1 THEN 'Night (00:00-03:59 IST)' ELSE 'Day (04:00-23:59 IST)' END AS daypart,
                   COUNT(*) AS delivered_orders, ROUND(AVG(gmv), 2) AS aov_gmv_inr
            FROM orders_delivered WHERE since_launch = 1
            GROUP BY is_night ORDER BY is_night DESC;
        """,
    },
    "Q5 & Q9: What are the on-time delivery % and refund rates for night vs day?": {
        "keywords": ["q5", "q9", "on-time", "on time", "sla", "promised", "refund rate", "refunded"],
        "description": "Q5 & Q9: Night vs Day on-time delivery SLA % and refunded GMV % since launch.",
        "sql": """
            SELECT CASE WHEN is_night = 1 THEN 'Night (00:00-03:59 IST)' ELSE 'Day (04:00-23:59 IST)' END AS daypart,
                   COUNT(*) AS delivered_orders,
                   ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*), 4) AS on_time_pct,
                   ROUND(SUM(gmv), 2) AS gross_gmv_inr,
                   ROUND(SUM(refunded_gmv), 2) AS refunded_gmv_inr,
                   ROUND(100.0 * SUM(refunded_gmv) / SUM(gmv), 4) AS refund_rate_pct
            FROM orders_delivered WHERE since_launch = 1
            GROUP BY is_night ORDER BY is_night DESC;
        """,
    },
    "Q6: What is the contribution margin per order for night vs day?": {
        "keywords": ["q6", "contribution margin per order", "night vs day margin", "daypart margin", "profitable"],
        "description": "Q6: Full revenue, cost, fixed store-night cost, and contribution margin per order (Night vs Day).",
        "sql": """
            WITH ue AS (
                SELECT o.is_night,
                       (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_rev,
                       r.rider_cost_per_order AS rider_cost,
                       p.packaging_cost_per_order AS pkg_cost
                FROM orders_delivered o
                JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
                CROSS JOIN cost_params p
                WHERE o.since_launch = 1
            ),
            sn AS (SELECT 1 AS is_night, SUM(store_night_cost) AS store_cost FROM store_night_grid)
            SELECT CASE WHEN ue.is_night = 1 THEN 'Night (00:00-03:59 IST)' ELSE 'Day (04:00-23:59 IST)' END AS daypart,
                   COUNT(*) AS delivered_orders,
                   ROUND(SUM(ue.net_rev), 2) AS net_revenue_inr,
                   ROUND(SUM(ue.rider_cost), 2) AS rider_cost_inr,
                   ROUND(SUM(ue.pkg_cost), 2) AS packaging_cost_inr,
                   ROUND(COALESCE(sn.store_cost, 0), 2) AS night_store_cost_inr,
                   ROUND(SUM(ue.net_rev) - SUM(ue.rider_cost) - SUM(ue.pkg_cost) - COALESCE(sn.store_cost, 0), 2) AS total_cm_inr,
                   ROUND((SUM(ue.net_rev) - SUM(ue.rider_cost) - SUM(ue.pkg_cost) - COALESCE(sn.store_cost, 0)) / COUNT(*), 2) AS cm_per_order_inr
            FROM ue LEFT JOIN sn ON ue.is_night = sn.is_night
            GROUP BY ue.is_night ORDER BY ue.is_night DESC;
        """,
    },
    "Q7: Which city and dark stores have the worst (or best) night contribution margin?": {
        "keywords": ["q7", "worst", "which city", "lowest", "most negative", "negative", "store", "city margin", "sben01", "hyderabad", "break-even"],
        "description": "Q7 + Store drill-down: Night contribution margin across all 16 night-enabled stores.",
        "sql": """
            WITH so AS (
                SELECT o.store_id, o.city, COUNT(*) AS night_orders,
                       SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost_per_order - p.packaging_cost_per_order) AS var_cm
                FROM orders_delivered o
                JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
                CROSS JOIN cost_params p
                WHERE o.since_launch = 1 AND o.is_night = 1
                GROUP BY o.store_id, o.city
            ),
            sf AS (SELECT store_id, city, COUNT(*) AS store_nights, SUM(store_night_cost) AS fixed_cost FROM store_night_grid GROUP BY store_id, city)
            SELECT sf.store_id, sf.city, COALESCE(so.night_orders, 0) AS night_orders,
                   ROUND(1.0 * COALESCE(so.night_orders, 0) / sf.store_nights, 2) AS orders_per_night,
                   ROUND(COALESCE(so.var_cm, 0), 2) AS variable_cm_inr,
                   ROUND(sf.fixed_cost, 2) AS fixed_store_cost_inr,
                   ROUND(COALESCE(so.var_cm, 0) - sf.fixed_cost, 2) AS total_cm_inr,
                   ROUND((COALESCE(so.var_cm, 0) - sf.fixed_cost) / so.night_orders, 2) AS cm_per_order_inr
            FROM sf LEFT JOIN so ON sf.store_id = so.store_id
            ORDER BY cm_per_order_inr ASC;
        """,
    },
    "Q8: What is the night customer repeat rate since launch?": {
        "keywords": ["q8", "repeat rate", "repeat", "habit", "2 or more", "retention"],
        "description": "Q8: Share of active night customers (>=1 night order) who placed 2 or more night orders.",
        "sql": """
            WITH cn AS (
                SELECT customer_id, COUNT(DISTINCT order_id) AS night_orders
                FROM orders_delivered WHERE since_launch = 1 AND is_night = 1
                GROUP BY customer_id
            )
            SELECT COUNT(*) AS customers_with_1plus_night_orders,
                   SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS customers_with_2plus_night_orders,
                   ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate_pct
            FROM cn;
        """,
    },
    "Q10 & Q11: How many duplicate rows were removed and how many raw UTC rows existed?": {
        "keywords": ["q10", "q11", "duplicate", "duplicates", "utc", "timestamp", "legacy_pos", "audit", "data quality"],
        "description": "Q10 & Q11: Exact data-quality audit counts from raw orders.csv cleaning.",
        "sql": """
            SELECT issue_category, action, row_count
            FROM audit_summary
            ORDER BY row_count DESC;
        """,
    },
    "Q12: Did free delivery increase night orders and contribution margin in the experiment?": {
        "keywords": ["q12", "experiment", "free delivery", "lift", "control", "treatment", "ab test", "subsidy"],
        "description": "Q12 + Financial readout: Free-delivery vs Control conversion, night orders/user, % lift, and variable CM.",
        "sql": """
            WITH cn AS (
                SELECT o.customer_id, COUNT(*) AS night_orders, SUM(o.gmv) AS gmv,
                       SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - r.rider_cost_per_order - p.packaging_cost_per_order) AS var_cm
                FROM orders_delivered o
                JOIN cost_rider_by_hour r ON o.hour_ist = r.hour
                CROSS JOIN cost_params p
                WHERE o.since_launch = 1 AND o.is_night = 1
                GROUP BY o.customer_id
            )
            SELECT e.experiment_group,
                   COUNT(*) AS assigned_users,
                   SUM(CASE WHEN COALESCE(cn.night_orders, 0) > 0 THEN 1 ELSE 0 END) AS converted_users,
                   ROUND(100.0 * SUM(CASE WHEN COALESCE(cn.night_orders, 0) > 0 THEN 1 ELSE 0 END) / COUNT(*), 2) AS conversion_pct,
                   SUM(COALESCE(cn.night_orders, 0)) AS night_orders,
                   ROUND(1.0 * SUM(COALESCE(cn.night_orders, 0)) / COUNT(*), 6) AS night_orders_per_user,
                   ROUND(SUM(COALESCE(cn.var_cm, 0.0)) / COUNT(*), 2) AS var_cm_per_user_inr
            FROM experiment_assignment e
            LEFT JOIN cn ON e.customer_id = cn.customer_id
            GROUP BY e.experiment_group
            ORDER BY e.experiment_group DESC;
        """,
    },
}


def format_ask_result_df(df: pd.DataFrame) -> pd.DataFrame:
    """Format integer, currency (INR), percentage, and rate columns cleanly for UI display."""
    disp = df.copy()
    for col in disp.columns:
        cl = col.lower()
        if pd.api.types.is_integer_dtype(disp[col]):
            disp[col] = disp[col].map(lambda v: f"{int(v):,}" if pd.notna(v) else "")
        elif pd.api.types.is_float_dtype(disp[col]):
            if "inr" in cl or "gmv" in cl or "revenue" in cl or "cost" in cl or "_cm" in cl or cl.startswith("cm_"):
                disp[col] = disp[col].map(lambda v: f"₹{v:,.2f}" if pd.notna(v) else "")
            elif "pct" in cl or "rate" in cl or "share" in cl:
                disp[col] = disp[col].map(lambda v: f"{v:,.2f}%" if pd.notna(v) else "")
            elif "per_user" in cl:
                disp[col] = disp[col].map(lambda v: f"{v:,.4f}" if pd.notna(v) else "")
            else:
                disp[col] = disp[col].map(lambda v: f"{v:,.2f}" if pd.notna(v) else "")
    return disp


def answer_natural_language_question(question_text: str, db_path: Path = DB_PATH) -> dict[str, Any]:
    """Match a natural-language question strictly against predefined, audited read-only SQL queries.

    Never executes user-supplied SQL; returns explicit status ('ok', 'empty', 'unrecognized', 'db_error').
    """
    if question_text is None or not str(question_text).strip():
        return {
            "status": "empty",
            "matched_question": None,
            "description": "Please select a predefined question or enter a non-empty business question.",
            "sql": "",
            "result_df": pd.DataFrame(),
            "formatted_df": pd.DataFrame(),
        }

    q_low = str(question_text).strip().lower()
    exact_map = {k.lower(): k for k in PREDEFINED_ASK_QUERIES}
    if q_low in exact_map:
        matched_key = exact_map[q_low]
    else:
        best_key = None
        best_score = 0
        for title, meta in PREDEFINED_ASK_QUERIES.items():
            score = sum(2 if " " in kw else 1 for kw in meta["keywords"] if kw in q_low)
            if score > best_score:
                best_score = score
                best_key = title
        if best_score == 0 or best_key is None:
            return {
                "status": "unrecognized",
                "matched_question": None,
                "description": (
                    "No matching audited SQL query found for that prompt. For security and accuracy, "
                    "Ask the Data never executes arbitrary SQL—please ask about orders, Net GMV, cities/stores, "
                    "night vs day AOV/SLA/refunds, contribution margin, repeat rate, data-quality counts, or the experiment."
                ),
                "sql": "",
                "result_df": pd.DataFrame(),
                "formatted_df": pd.DataFrame(),
            }
        matched_key = best_key

    entry = PREDEFINED_ASK_QUERIES[matched_key]
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
            df = pd.read_sql_query(entry["sql"], conn)
    except sqlite3.Error as exc:
        return {
            "status": "db_error",
            "matched_question": matched_key,
            "description": f"Read-only database error: {exc}",
            "sql": entry["sql"].strip(),
            "result_df": pd.DataFrame(),
            "formatted_df": pd.DataFrame(),
        }

    return {
        "status": "ok",
        "matched_question": matched_key,
        "description": entry["description"],
        "sql": entry["sql"].strip(),
        "result_df": df,
        "formatted_df": format_ask_result_df(df),
    }


if __name__ == "__main__":
    print("=== BONUS A: OBSERVATIONAL DAYTIME BEHAVIOUR ===")
    ba = analyze_daytime_behaviour_of_night_customers()
    print(ba["cohort_table"].to_string(index=False))
    print("Tests:", ba["tests"])

    print("\n=== BONUS B: 4-WEEK NIGHT DEMAND FORECAST ===")
    bb = forecast_night_demand_4_weeks()
    print("Cutoff:", bb["dataset_cutoff_date"], "| Horizon:", bb["forecast_horizon_label"])
    print("PI Methodology:", bb["pi_methodology"])
    print("\nHoldout Validation (Weeks 15-16):\n", bb["validation_metrics"].to_string(index=False))
    print("\n4-Week Forecast Summary (Weeks 17-20):\n", bb["future_weekly_4w"].to_string(index=False))
