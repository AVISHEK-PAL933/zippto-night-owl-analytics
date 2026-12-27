"""Phase 5: Free-delivery A/B experiment analysis & statistical testing.

Uses customer_id (N=42,000) as the unit of randomization and fast chunked NumPy
bootstrap (default n_boot=5,000, seed=42) for user-level means and cluster ratios.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from src.business_metrics import _load_sql_statements
from src.config import DB_PATH, LAUNCH_DATE_IST, PROCESSED_DATA_DIR, RAW_DATA_DIR, SQL_DIR


def run_sql_experiment_queries(
    db_path: Path = DB_PATH,
    sql_path: Path = SQL_DIR / "04_experiment_analysis.sql",
) -> dict[str, pd.DataFrame]:
    """Execute all 4 experiment analysis SQL queries."""
    stmts = _load_sql_statements(sql_path)
    if len(stmts) != 4:
        raise ValueError(f"Expected 4 SQL statements in {sql_path}, found {len(stmts)}.")
    names = ["city_balance", "pre_launch_balance", "primary_metrics", "weekly_novelty"]
    results: dict[str, pd.DataFrame] = {}
    with sqlite3.connect(db_path) as conn:
        for name, stmt in zip(names, stmts):
            results[name] = pd.read_sql_query(stmt, conn)
    return results


def _two_proportion_z_test(k1: int, n1: int, k2: int, n2: int) -> dict[str, float]:
    """Two-sided two-proportion z-test with unpooled 95% Wald CI."""
    p1 = k1 / n1
    p2 = k2 / n2
    diff = p1 - p2
    p_pool = (k1 + k2) / (n1 + n2)
    se_pool = np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2))
    z_stat = diff / se_pool if se_pool > 0 else 0.0
    p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))

    se_unpooled = np.sqrt(p1 * (1.0 - p1) / n1 + p2 * (1.0 - p2) / n2)
    z_crit = stats.norm.ppf(0.975)
    ci_low = diff - z_crit * se_unpooled
    ci_high = diff + z_crit * se_unpooled
    rel_lift_pct = (diff / p2 * 100.0) if p2 > 0 else np.nan
    return {
        "treatment": float(p1),
        "control": float(p2),
        "abs_diff": float(diff),
        "rel_lift_pct": float(rel_lift_pct),
        "ci_95_low": float(ci_low),
        "ci_95_high": float(ci_high),
        "z_stat": float(z_stat),
        "p_value": p_val,
    }


def _welch_ttest_summary(x_treat: np.ndarray, x_ctrl: np.ndarray) -> dict[str, float]:
    """Two-sided Welch's t-test with 95% confidence interval for difference in means."""
    m1, m2 = float(np.mean(x_treat)), float(np.mean(x_ctrl))
    v1, v2 = float(np.var(x_treat, ddof=1)), float(np.var(x_ctrl, ddof=1))
    n1, n2 = len(x_treat), len(x_ctrl)
    diff = m1 - m2
    se = np.sqrt(v1 / n1 + v2 / n2)
    t_stat, p_val = stats.ttest_ind(x_treat, x_ctrl, equal_var=False)
    df_num = (v1 / n1 + v2 / n2) ** 2
    df_den = ((v1 / n1) ** 2) / (n1 - 1) + ((v2 / n2) ** 2) / (n2 - 1)
    df = df_num / df_den if df_den > 0 else n1 + n2 - 2
    t_crit = stats.t.ppf(0.975, df=df)
    rel_lift_pct = (diff / m2 * 100.0) if m2 != 0 else np.nan
    return {
        "treatment": m1,
        "control": m2,
        "abs_diff": diff,
        "rel_lift_pct": float(rel_lift_pct),
        "ci_95_low": float(diff - t_crit * se),
        "ci_95_high": float(diff + t_crit * se),
        "t_stat": float(t_stat),
        "p_value": float(p_val),
    }


def _user_mean_bootstrap(
    x_treat: np.ndarray,
    x_ctrl: np.ndarray,
    n_boot: int = 5000,
    seed: int = 42,
    batch_size: int = 250,
) -> dict[str, float]:
    """Chunked vectorized user-level bootstrap for difference in per-user means."""
    rng = np.random.default_rng(seed)
    obs_t = float(np.mean(x_treat))
    obs_c = float(np.mean(x_ctrl))
    obs_diff = obs_t - obs_c

    nt, nc = len(x_treat), len(x_ctrl)
    diffs = np.empty(n_boot, dtype=float)
    pos = 0
    while pos < n_boot:
        b = min(batch_size, n_boot - pos)
        it = rng.integers(0, nt, size=(b, nt))
        ic = rng.integers(0, nc, size=(b, nc))
        diffs[pos : pos + b] = x_treat[it].mean(axis=1) - x_ctrl[ic].mean(axis=1)
        pos += b

    se = float(np.std(diffs, ddof=1))
    ci_low, ci_high = np.percentile(diffs, [2.5, 97.5])
    z_stat = obs_diff / se if se > 0 else 0.0
    p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))
    return {
        "treatment": obs_t,
        "control": obs_c,
        "abs_diff": obs_diff,
        "rel_lift_pct": float(obs_diff / obs_c * 100.0) if obs_c != 0 else np.nan,
        "boot_ci_95_low": float(ci_low),
        "boot_ci_95_high": float(ci_high),
        "boot_se": se,
        "boot_p_value": p_val,
    }


def _cluster_ratio_bootstrap(
    num_t: np.ndarray,
    den_t: np.ndarray,
    num_c: np.ndarray,
    den_c: np.ndarray,
    n_boot: int = 5000,
    seed: int = 42,
    batch_size: int = 250,
) -> dict[str, float]:
    """Chunked vectorized user-level cluster bootstrap for order-level ratios (AOV, CM/order)."""
    rng = np.random.default_rng(seed)
    obs_t = float(num_t.sum() / den_t.sum())
    obs_c = float(num_c.sum() / den_c.sum())
    obs_diff = obs_t - obs_c

    nt, nc = len(num_t), len(num_c)
    diffs = np.empty(n_boot, dtype=float)
    pos = 0
    while pos < n_boot:
        b = min(batch_size, n_boot - pos)
        it = rng.integers(0, nt, size=(b, nt))
        ic = rng.integers(0, nc, size=(b, nc))
        rt = num_t[it].sum(axis=1) / den_t[it].sum(axis=1)
        rc = num_c[ic].sum(axis=1) / den_c[ic].sum(axis=1)
        diffs[pos : pos + b] = rt - rc
        pos += b

    se = float(np.std(diffs, ddof=1))
    ci_low, ci_high = np.percentile(diffs, [2.5, 97.5])
    z_stat = obs_diff / se if se > 0 else 0.0
    p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))
    return {
        "treatment": obs_t,
        "control": obs_c,
        "abs_diff": obs_diff,
        "rel_lift_pct": float(obs_diff / obs_c * 100.0) if obs_c != 0 else np.nan,
        "ci_95_low": float(ci_low),
        "ci_95_high": float(ci_high),
        "boot_se": se,
        "p_value": p_val,
    }


def run_experiment_analysis(
    processed_dir: Path = PROCESSED_DATA_DIR,
    raw_dir: Path = RAW_DATA_DIR,
    n_boot: int = 5000,
    seed: int = 42,
) -> dict[str, Any]:
    """Run complete Phase 5 experiment evaluation: randomization, metrics, tests, novelty."""
    exp = pd.read_csv(processed_dir / "experiment_assignment_clean.csv")
    customers = pd.read_csv(processed_dir / "customers_clean.csv")
    stores = pd.read_csv(processed_dir / "stores_clean.csv")
    usecols = [
        "order_id",
        "customer_id",
        "order_date_ist",
        "hour_ist",
        "is_night",
        "since_launch",
        "week_num",
        "gmv",
        "discount",
        "delivery_fee",
        "refunded_gmv",
    ]
    delivered = pd.read_csv(processed_dir / "orders_delivered_clean.csv", usecols=usecols)
    rider_cost = pd.read_csv(processed_dir / "cost_rider_by_hour_clean.csv")
    with open(raw_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
        cs = json.load(f)

    gm_rate = float(cs["gross_margin_on_goods"])
    pkg_cost = float(cs["packaging_cost_per_order"])
    store_cost_night = float(cs["night_store_cost_per_store_per_night_inr"])

    for c in ["is_night", "since_launch"]:
        delivered[c] = delivered[c].astype(bool)

    delivered = delivered.merge(rider_cost, left_on="hour_ist", right_on="hour", how="left")
    delivered["net_revenue"] = gm_rate * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
    delivered["var_cm"] = delivered["net_revenue"] - delivered["rider_cost_per_order"] - pkg_cost

    # 1. Randomization Validation
    arm_counts = exp["experiment_group"].value_counts()
    n_treat = int(arm_counts["free_delivery"])
    n_ctrl = int(arm_counts["control"])
    srm_stat, srm_p = stats.chisquare([n_treat, n_ctrl], f_exp=[len(exp) / 2.0, len(exp) / 2.0])

    exp_cust = exp.merge(customers, on="customer_id", how="left")
    city_ct = pd.crosstab(exp_cust["experiment_group"], exp_cust["city"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(city_ct)

    pre_orders = delivered[~delivered["since_launch"]]
    pre_u = pre_orders.groupby("customer_id", as_index=False).agg(
        pre_orders=("order_id", "nunique"), pre_gmv=("gmv", "sum")
    )
    pre_df = exp.merge(pre_u, on="customer_id", how="left")
    pre_df["pre_orders"] = pre_df["pre_orders"].fillna(0.0)
    pre_df["pre_gmv"] = pre_df["pre_gmv"].fillna(0.0)
    pre_df["pre_active"] = (pre_df["pre_orders"] > 0).astype(int)

    pt = pre_df[pre_df["experiment_group"] == "free_delivery"]
    pc = pre_df[pre_df["experiment_group"] == "control"]

    randomization = {
        "total_assigned_users": len(exp),
        "free_delivery_users": n_treat,
        "control_users": n_ctrl,
        "duplicate_assignments": int(exp["customer_id"].duplicated().sum()),
        "missing_customer_matches": int(exp_cust["city"].isna().sum()),
        "srm_chi2": float(srm_stat),
        "srm_p_value": float(srm_p),
        "city_chi2": float(city_chi2),
        "city_p_value": float(city_p),
        "city_table": city_ct,
        "pre_orders_per_user": _welch_ttest_summary(pt["pre_orders"].values, pc["pre_orders"].values),
        "pre_gmv_per_user": _welch_ttest_summary(pt["pre_gmv"].values, pc["pre_gmv"].values),
        "pre_active_rate": _two_proportion_z_test(
            int(pt["pre_active"].sum()), len(pt), int(pc["pre_active"].sum()), len(pc)
        ),
    }

    # 2. User-Level Post-Launch Night Outcomes (Variable CM + Fully-Allocated CM)
    night_sl = delivered[delivered["since_launch"] & delivered["is_night"]].copy()
    n_nights = len(
        pd.date_range(pd.Timestamp(LAUNCH_DATE_IST[:10]), pd.Timestamp(night_sl["order_date_ist"].max()), freq="D")
    )
    n_night_stores = int(stores["night_enabled"].astype(bool).sum())
    total_night_store_cost = n_night_stores * n_nights * store_cost_night
    store_cost_per_night_order = total_night_store_cost / len(night_sl)
    night_sl["full_cm"] = night_sl["var_cm"] - store_cost_per_night_order

    u_night = night_sl.groupby("customer_id", as_index=False).agg(
        night_orders=("order_id", "nunique"),
        night_gmv=("gmv", "sum"),
        night_discount=("discount", "sum"),
        night_delivery_fee=("delivery_fee", "sum"),
        night_refunded_gmv=("refunded_gmv", "sum"),
        net_revenue=("net_revenue", "sum"),
        var_cm=("var_cm", "sum"),
        full_cm=("full_cm", "sum"),
    )
    user_df = exp.merge(u_night, on="customer_id", how="left")
    for c in [
        "night_orders", "night_gmv", "night_discount", "night_delivery_fee",
        "night_refunded_gmv", "net_revenue", "var_cm", "full_cm",
    ]:
        user_df[c] = user_df[c].fillna(0.0)
    user_df["converted"] = (user_df["night_orders"] > 0).astype(int)

    ut = user_df[user_df["experiment_group"] == "free_delivery"]
    uc = user_df[user_df["experiment_group"] == "control"]

    # Statistical tests (Welch + 5,000-iter user-level bootstrap)
    conversion_res = _two_proportion_z_test(int(ut["converted"].sum()), len(ut), int(uc["converted"].sum()), len(uc))
    frequency_welch = _welch_ttest_summary(ut["night_orders"].values, uc["night_orders"].values)
    frequency_boot = _user_mean_bootstrap(ut["night_orders"].values, uc["night_orders"].values, n_boot=n_boot, seed=seed)
    frequency_res = {**frequency_welch, **frequency_boot}

    aov_res = _cluster_ratio_bootstrap(
        ut["night_gmv"].values, ut["night_orders"].values,
        uc["night_gmv"].values, uc["night_orders"].values,
        n_boot=n_boot, seed=seed,
    )
    var_cm_per_order_res = _cluster_ratio_bootstrap(
        ut["var_cm"].values, ut["night_orders"].values,
        uc["var_cm"].values, uc["night_orders"].values,
        n_boot=n_boot, seed=seed,
    )
    var_cm_per_user_welch = _welch_ttest_summary(ut["var_cm"].values, uc["var_cm"].values)
    var_cm_per_user_boot = _user_mean_bootstrap(ut["var_cm"].values, uc["var_cm"].values, n_boot=n_boot, seed=seed)
    var_cm_per_user_res = {**var_cm_per_user_welch, **var_cm_per_user_boot}

    full_cm_per_order_res = _cluster_ratio_bootstrap(
        ut["full_cm"].values, ut["night_orders"].values,
        uc["full_cm"].values, uc["night_orders"].values,
        n_boot=n_boot, seed=seed,
    )
    full_cm_per_user_welch = _welch_ttest_summary(ut["full_cm"].values, uc["full_cm"].values)
    full_cm_per_user_boot = _user_mean_bootstrap(ut["full_cm"].values, uc["full_cm"].values, n_boot=n_boot, seed=seed)
    full_cm_per_user_res = {**full_cm_per_user_welch, **full_cm_per_user_boot}

    financial = {
        "n_boot_iterations": n_boot,
        "random_seed": seed,
        "total_night_orders_treat": int(ut["night_orders"].sum()),
        "total_night_orders_ctrl": int(uc["night_orders"].sum()),
        "avg_delivery_fee_treat": round(float(ut["night_delivery_fee"].sum() / ut["night_orders"].sum()), 2),
        "avg_delivery_fee_ctrl": round(float(uc["night_delivery_fee"].sum() / uc["night_orders"].sum()), 2),
        "total_var_cm_treat": round(float(ut["var_cm"].sum()), 2),
        "total_var_cm_ctrl": round(float(uc["var_cm"].sum()), 2),
        "total_full_cm_treat": round(float(ut["full_cm"].sum()), 2),
        "total_full_cm_ctrl": round(float(uc["full_cm"].sum()), 2),
        "incremental_var_cm_treat_arm": round(float(var_cm_per_user_res["abs_diff"] * len(ut)), 2),
        "projected_rollout_8w_impact_all_42k": round(float(var_cm_per_user_res["abs_diff"] * len(exp)), 2),
        "waived_fee_revenue_foregone_treat": round(float(ut["night_orders"].sum() * 25.0), 2),
    }

    metrics = {
        "conversion": conversion_res,
        "frequency_orders_per_user": frequency_res,
        "aov_gmv_cluster_boot": aov_res,
        "var_cm_per_order_cluster_boot": var_cm_per_order_res,
        "var_cm_per_user": var_cm_per_user_res,
        "full_cm_per_order_cluster_boot": full_cm_per_order_res,
        "full_cm_per_user": full_cm_per_user_res,
        "financial": financial,
    }

    # 3. Weekly Novelty Effect Analysis (Weeks 9..16 = Launch Weeks 1..8)
    night_exp = night_sl.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="inner")
    weekly_rows = []
    for wk in sorted(night_exp["week_num"].unique()):
        sub = night_exp[night_exp["week_num"] == wk]
        u_wk = sub.groupby("customer_id", as_index=False).agg(
            orders=("order_id", "nunique"), gmv=("gmv", "sum"), var_cm=("var_cm", "sum"), full_cm=("full_cm", "sum")
        )
        wdf = exp[["customer_id", "experiment_group"]].merge(u_wk, on="customer_id", how="left")
        for c in ["orders", "gmv", "var_cm", "full_cm"]:
            wdf[c] = wdf[c].fillna(0.0)
        wdf["conv"] = (wdf["orders"] > 0).astype(int)

        wt = wdf[wdf["experiment_group"] == "free_delivery"]
        wc = wdf[wdf["experiment_group"] == "control"]

        freq_w = _welch_ttest_summary(wt["orders"].values, wc["orders"].values)
        conv_w = _two_proportion_z_test(int(wt["conv"].sum()), len(wt), int(wc["conv"].sum()), len(wc))
        cm_u_w = _welch_ttest_summary(wt["var_cm"].values, wc["var_cm"].values)

        weekly_rows.append(
            {
                "week_num": int(wk),
                "launch_week": int(wk - 8),
                "treat_orders": int(wt["orders"].sum()),
                "ctrl_orders": int(wc["orders"].sum()),
                "treat_orders_per_user": round(freq_w["treatment"], 5),
                "ctrl_orders_per_user": round(freq_w["control"], 5),
                "freq_lift_pct": round(freq_w["rel_lift_pct"], 2),
                "freq_p_value": round(freq_w["p_value"], 6),
                "treat_conv_pct": round(conv_w["treatment"] * 100, 2),
                "ctrl_conv_pct": round(conv_w["control"] * 100, 2),
                "conv_diff_pp": round(conv_w["abs_diff"] * 100, 2),
                "treat_aov": round(float(wt["gmv"].sum() / wt["orders"].sum()), 2),
                "ctrl_aov": round(float(wc["gmv"].sum() / wc["orders"].sum()), 2),
                "treat_var_cm_per_order": round(float(wt["var_cm"].sum() / wt["orders"].sum()), 2),
                "ctrl_var_cm_per_order": round(float(wc["var_cm"].sum() / wc["orders"].sum()), 2),
                "treat_var_cm_per_user": round(cm_u_w["treatment"], 3),
                "ctrl_var_cm_per_user": round(cm_u_w["control"], 3),
                "var_cm_user_diff": round(cm_u_w["abs_diff"], 3),
                "var_cm_user_p_value": round(cm_u_w["p_value"], 6),
            }
        )
    weekly_df = pd.DataFrame(weekly_rows)

    slope, _, r_val, trend_p, _ = stats.linregress(
        weekly_df["launch_week"].values, weekly_df["freq_lift_pct"].values
    )
    novelty_trend = {
        "lift_slope_pp_per_week": round(float(slope), 4),
        "r_squared": round(float(r_val**2), 4),
        "trend_p_value": round(float(trend_p), 6),
        "early_weeks_1_2_avg_lift_pct": round(
            float(weekly_df.loc[weekly_df["launch_week"].isin([1, 2]), "freq_lift_pct"].mean()), 2
        ),
        "late_weeks_7_8_avg_lift_pct": round(
            float(weekly_df.loc[weekly_df["launch_week"].isin([7, 8]), "freq_lift_pct"].mean()), 2
        ),
    }

    return {
        "randomization": randomization,
        "metrics": metrics,
        "weekly": weekly_df,
        "novelty_trend": novelty_trend,
    }


if __name__ == "__main__":
    res = run_experiment_analysis(n_boot=5000, seed=42)
    r = res["randomization"]
    print("=== 1. RANDOMIZATION VALIDATION ===")
    print(f"Users: total={r['total_assigned_users']:,}, free_delivery={r['free_delivery_users']:,}, control={r['control_users']:,}")
    print(f"SRM chi2={r['srm_chi2']:.4f}, p={r['srm_p_value']:.4f} | City chi2={r['city_chi2']:.4f}, p={r['city_p_value']:.4f}")
    print(f"Pre-orders/user p={r['pre_orders_per_user']['p_value']:.4f} | Pre-GMV/user p={r['pre_gmv_per_user']['p_value']:.4f} | Pre-active p={r['pre_active_rate']['p_value']:.4f}")

    print("\n=== 2. PRIMARY EXPERIMENT METRICS (5,000-ITER USER BOOTSTRAP + WELCH) ===")
    for k in [
        "conversion", "frequency_orders_per_user", "aov_gmv_cluster_boot",
        "var_cm_per_order_cluster_boot", "var_cm_per_user",
        "full_cm_per_order_cluster_boot", "full_cm_per_user",
    ]:
        m = res["metrics"][k]
        ci_l = m.get("boot_ci_95_low", m["ci_95_low"])
        ci_h = m.get("boot_ci_95_high", m["ci_95_high"])
        print(
            f"{k:32s} | T={m['treatment']:.4f} | C={m['control']:.4f} | diff={m['abs_diff']:+.4f} "
            f"({m['rel_lift_pct']:+.2f}%) | 95%CI=[{ci_l:+.4f}, {ci_h:+.4f}] | p={m['p_value']:.6g}"
        )

    print("\n=== 3. FINANCIAL IMPACT ===")
    for k, v in res["metrics"]["financial"].items():
        print(f"  {k:38s}: {v}")

    print("\n=== 4. WEEKLY NOVELTY ANALYSIS ===")
    print(res["weekly"].to_string(index=False))

    print("\n=== 5. NOVELTY TREND ===")
    for k, v in res["novelty_trend"].items():
        print(f"  {k:34s}: {v}")
