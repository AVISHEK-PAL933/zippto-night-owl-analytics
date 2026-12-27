"""Tests for Phase 5 experiment analysis, randomization, 5000-bootstrap CIs, and SQL/Python parity."""

import pytest

from src.experiment_analysis import run_experiment_analysis, run_sql_experiment_queries


@pytest.fixture(scope="module")
def exp_results():
    sql_res = run_sql_experiment_queries()
    py_res = run_experiment_analysis(n_boot=5000, seed=42)
    return sql_res, py_res


def test_experiment_sql_queries_execute(exp_results):
    sql_res, _ = exp_results
    assert set(sql_res.keys()) == {"city_balance", "pre_launch_balance", "primary_metrics", "weekly_novelty"}
    assert len(sql_res["primary_metrics"]) == 2
    assert len(sql_res["weekly_novelty"]) == 16  # 8 launch weeks x 2 arms


def test_randomization_and_sql_python_parity(exp_results):
    sql_res, py_res = exp_results

    r = py_res["randomization"]
    assert r["total_assigned_users"] == 42000
    assert r["duplicate_assignments"] == 0
    assert r["missing_customer_matches"] == 0
    assert r["srm_p_value"] > 0.05
    assert r["city_p_value"] > 0.05

    pm = sql_res["primary_metrics"].set_index("experiment_group")
    assert abs(float(pm.loc["free_delivery", "night_orders_per_user"]) - py_res["metrics"]["frequency_orders_per_user"]["treatment"]) < 1e-5
    assert abs(float(pm.loc["control", "night_orders_per_user"]) - py_res["metrics"]["frequency_orders_per_user"]["control"]) < 1e-5
    assert abs(float(pm.loc["free_delivery", "var_cm_per_assigned_user"]) - py_res["metrics"]["var_cm_per_user"]["treatment"]) < 0.01
    assert abs(float(pm.loc["control", "var_cm_per_assigned_user"]) - py_res["metrics"]["var_cm_per_user"]["control"]) < 0.01
    assert abs(float(pm.loc["free_delivery", "full_cm_per_assigned_user"]) - py_res["metrics"]["full_cm_per_user"]["treatment"]) < 0.01
    assert abs(float(pm.loc["control", "full_cm_per_assigned_user"]) - py_res["metrics"]["full_cm_per_user"]["control"]) < 0.01

    # Total fully-allocated CM across both arms must reconcile with overall night total CM (-631,513.43)
    tot_full = py_res["metrics"]["financial"]["total_full_cm_treat"] + py_res["metrics"]["financial"]["total_full_cm_ctrl"]
    assert abs(tot_full - (-631513.43)) < 0.50


def test_statistical_significance_and_novelty_decay(exp_results):
    _, py_res = exp_results
    m = py_res["metrics"]
    # Conversion lift is NOT statistically significant (p ~ 0.377)
    assert m["conversion"]["p_value"] > 0.05
    # Frequency lift (+14.86%) IS highly statistically significant
    assert m["frequency_orders_per_user"]["p_value"] < 1e-6
    assert m["frequency_orders_per_user"]["boot_ci_95_low"] > 0
    # Variable CM per assigned user is significantly NEGATIVE (-₹12.48/user)
    assert m["var_cm_per_user"]["p_value"] < 1e-10
    assert m["var_cm_per_user"]["boot_ci_95_high"] < 0
    # Novelty decay: weekly lift declines significantly over the 8 launch weeks
    assert py_res["novelty_trend"]["lift_slope_pp_per_week"] < -3.0
    assert py_res["novelty_trend"]["trend_p_value"] < 0.01
