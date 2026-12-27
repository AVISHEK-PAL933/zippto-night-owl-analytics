"""Targeted unit + single-load integration tests for Phase 3 business metrics."""

import pandas as pd
import pytest

from src.business_metrics import (
    build_comparison_table,
    compute_metrics_from_frames,
    compute_python_business_questions,
    cross_validate_sql_vs_python,
    run_sql_business_questions,
)


@pytest.fixture(scope="module")
def live_phase3_results():
    """Load and execute SQL + Python business questions once per test session."""
    sql_res = run_sql_business_questions()
    py_res = compute_python_business_questions()
    comp = build_comparison_table(sql_res, py_res)
    return sql_res, py_res, comp


def test_small_fixture_business_calculations():
    """Fast in-memory unit test on a small synthetic fixture verifying core formulas."""
    delivered = pd.DataFrame(
        [
            # Pre-launch day order
            {
                "order_id": "O1", "customer_id": "C1", "store_id": "SBEN00", "city": "Bengaluru",
                "order_date_ist": "2026-09-20", "hour_ist": 12, "is_night": False, "since_launch": False,
                "is_refunded": False, "gmv": 500.0, "discount": 0.0, "delivery_fee": 15.0,
                "refunded_gmv": 0.0, "promised_minutes": 10, "delivered_minutes": 9.0,
            },
            # Post-launch night orders (C1 orders twice -> repeat user; C2 orders once)
            {
                "order_id": "O2", "customer_id": "C1", "store_id": "SBEN00", "city": "Bengaluru",
                "order_date_ist": "2026-09-28", "hour_ist": 1, "is_night": True, "since_launch": True,
                "is_refunded": True, "gmv": 400.0, "discount": 0.0, "delivery_fee": 0.0,
                "refunded_gmv": 100.0, "promised_minutes": 10, "delivered_minutes": 8.0,
            },
            {
                "order_id": "O3", "customer_id": "C1", "store_id": "SBEN00", "city": "Bengaluru",
                "order_date_ist": "2026-09-28", "hour_ist": 2, "is_night": True, "since_launch": True,
                "is_refunded": False, "gmv": 600.0, "discount": 0.0, "delivery_fee": 0.0,
                "refunded_gmv": 0.0, "promised_minutes": 10, "delivered_minutes": 12.0,
            },
            # Post-launch day order
            {
                "order_id": "O4", "customer_id": "C2", "store_id": "SBEN00", "city": "Bengaluru",
                "order_date_ist": "2026-09-28", "hour_ist": 14, "is_night": False, "since_launch": True,
                "is_refunded": False, "gmv": 500.0, "discount": 0.0, "delivery_fee": 15.0,
                "refunded_gmv": 0.0, "promised_minutes": 10, "delivered_minutes": 10.0,
            },
        ]
    )
    stores = pd.DataFrame([{"store_id": "SBEN00", "city": "Bengaluru", "night_enabled": True}])
    rider_cost = pd.DataFrame([{"hour": 1, "rider_cost_per_order": 58.0}, {"hour": 2, "rider_cost_per_order": 58.0}, {"hour": 12, "rider_cost_per_order": 34.0}, {"hour": 14, "rider_cost_per_order": 34.0}])
    exp = pd.DataFrame([{"customer_id": "C1", "experiment_group": "free_delivery"}, {"customer_id": "C2", "experiment_group": "control"}])
    cs = {"gross_margin_on_goods": 0.22, "packaging_cost_per_order": 7.0, "night_store_cost_per_store_per_night_inr": 2300.0}

    out = compute_metrics_from_frames(delivered, stores, rider_cost, exp, cs, q10_dups_removed=5, q11_raw_utc_rows=10)
    assert out["Q1"] == 4
    assert out["Q3_night_share_pct"] == round(2 / 3 * 100, 4)
    assert out["Q4_night_aov"] == 500.00
    assert out["Q5_night_ontime_pct"] == 50.0
    assert out["Q8_night_repeat_pct"] == 100.0
    assert out["Q9_night_refund_pct"] == 10.0
    assert out["Q10_dups_removed"] == 5
    assert out["Q11_raw_utc_rows"] == 10
    assert out["Q12_pct_lift"] is None  # Control rate is 0 -> undefined % lift handled safely


def test_all_12_sql_queries_execute(live_phase3_results):
    sql_res, _, _ = live_phase3_results
    assert len(sql_res) == 12
    for i in range(1, 13):
        df = sql_res[f"Q{i}"]
        assert len(df) >= 1, f"Q{i} returned empty DataFrame"


def test_sql_vs_python_match(live_phase3_results):
    sql_res, py_res, comp = live_phase3_results
    checks = cross_validate_sql_vs_python(sql_res=sql_res, py_res=py_res)
    failed = [k for k, ok in checks.items() if not ok]
    assert not failed, f"SQL vs Python mismatches: {failed}\n{comp[comp['status'] != 'PASS']}"
