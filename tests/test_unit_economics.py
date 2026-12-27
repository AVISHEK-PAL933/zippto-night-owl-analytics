"""Comprehensive automated unit & integration tests for Phase 4 unit economics."""

import pandas as pd
import pytest

from src.unit_economics import (
    compute_python_unit_economics,
    run_sql_unit_economics,
    validate_unit_economics_sql_vs_python,
)


@pytest.fixture(scope="module")
def ue_results():
    """Load SQL and Python unit economics once per test module."""
    sql_res = run_sql_unit_economics()
    py_res = compute_python_unit_economics()
    return sql_res, py_res


def test_unit_economics_sql_shapes(ue_results):
    sql_res, _ = ue_results
    assert set(sql_res.keys()) == {"daypart", "city_daypart", "hour_band", "hourly", "store_night"}
    assert len(sql_res["daypart"]) == 2
    assert len(sql_res["city_daypart"]) == 8
    assert len(sql_res["hour_band"]) == 4   # All 4 bands incl. 04:00-05:59 Early Day (0 orders)
    assert len(sql_res["hourly"]) == 24     # All 24 IST hours 0..23 represented
    assert len(sql_res["store_night"]) == 16
    hr = sql_res["hourly"].set_index("hour_ist")
    assert hr.loc[4, "daypart"] == "Day" and int(hr.loc[4, "orders"]) == 0
    assert hr.loc[5, "daypart"] == "Day" and int(hr.loc[5, "orders"]) == 0


def test_sql_vs_python_parity(ue_results):
    checks = validate_unit_economics_sql_vs_python()
    failed = [k for k, ok in checks.items() if not ok]
    assert not failed, f"Failed unit economics checks: {failed}"


def test_revenue_discount_rider_and_packaging_components(ue_results):
    sql_res, _ = ue_results
    dp = sql_res["daypart"].set_index("daypart")

    # Verify exact cost_sheet.json formula: 0.22 * (gross_gmv - total_discount) + total_delivery_fee
    for part in ["Night", "Day"]:
        expected_net_rev = round(
            0.22 * (dp.loc[part, "gross_gmv"] - dp.loc[part, "total_discount"]) + dp.loc[part, "total_delivery_fee"],
            2,
        )
        assert abs(dp.loc[part, "total_net_revenue"] - expected_net_rev) <= 0.05

        # Verify packaging = 7.0 * orders
        assert dp.loc[part, "total_packaging_cost"] == 7.0 * dp.loc[part, "orders"]

    # Verify night rider cost = 58.0 * night_orders
    assert dp.loc["Night", "total_rider_cost"] == 58.0 * dp.loc["Night", "orders"]


def test_refund_sensitivities_and_no_double_counting(ue_results):
    sql_res, py_res = ue_results
    dp = sql_res["daypart"].set_index("daypart")
    s = py_res["summary"]

    # Refund-adjusted margins must be strictly lower than baseline CM/order and match Python
    assert s["night_cm_after_full_refund"] < s["night_cm_after_margin_refund"] < s["night_cm_per_order"]
    assert abs(float(dp.loc["Night", "cm_per_order_after_margin_refund"]) - s["night_cm_after_margin_refund"]) <= 0.02
    assert abs(float(dp.loc["Night", "cm_per_order_after_full_refund"]) - s["night_cm_after_full_refund"]) <= 0.02


def test_store_night_cost_city_allocation_and_total_vs_per_order(ue_results):
    sql_res, py_res = ue_results
    s = py_res["summary"]
    cd = sql_res["city_daypart"]
    night_cd = cd[cd["daypart"] == "Night"]

    # 16 night-enabled stores * 56 nights = 896 store-nights * 2300 = 2,060,800
    assert s["total_store_nights"] == 896
    assert s["zero_order_store_nights"] == 0
    assert s["total_night_store_cost"] == 2060800.0

    # Each city has 4 night-enabled stores * 56 nights * 2300 = 515,200
    assert (night_cd["total_night_store_cost"] == 515200.0).all()
    assert abs(night_cd["total_cm"].sum() - s["night_total_cm"]) <= 0.05

    # Total vs per-order consistency across every city x daypart row
    for _, row in cd.iterrows():
        assert abs(round(row["total_cm"] / row["orders"], 2) - row["cm_per_order"]) <= 0.01


def test_synthetic_zero_order_store_night_incurs_fixed_cost(tmp_path):
    """Verify that a store-night with ZERO orders still incurs ₹2,300 fixed store cost."""
    proc = tmp_path / "processed"
    raw = tmp_path / "raw"
    proc.mkdir()
    raw.mkdir()

    # 2 night-enabled stores across 2 dates = 4 store-nights (4 * 2300 = 9200),
    # even though SBEN01 gets 0 orders on both nights and SBEN00 gets 0 orders on day 2!
    pd.DataFrame(
        [
            {"store_id": "SBEN00", "city": "Bengaluru", "night_enabled": True},
            {"store_id": "SBEN01", "city": "Bengaluru", "night_enabled": True},
        ]
    ).to_csv(proc / "stores_clean.csv", index=False)

    pd.DataFrame([{"hour": 1, "rider_cost_per_order": 58.0}, {"hour": 12, "rider_cost_per_order": 34.0}]).to_csv(
        proc / "cost_rider_by_hour_clean.csv", index=False
    )

    pd.DataFrame(
        [
            {
                "order_id": "O1", "store_id": "SBEN00", "city": "Bengaluru",
                "order_date_ist": "2026-09-28", "hour_ist": 1, "is_night": True, "since_launch": True,
                "gmv": 500.0, "discount": 0.0, "delivery_fee": 25.0, "refunded_gmv": 0.0,
            },
            {
                "order_id": "O2", "store_id": "SBEN00", "city": "Bengaluru",
                "order_date_ist": "2026-09-29", "hour_ist": 12, "is_night": False, "since_launch": True,
                "gmv": 500.0, "discount": 0.0, "delivery_fee": 15.0, "refunded_gmv": 0.0,
            },
        ]
    ).to_csv(proc / "orders_delivered_clean.csv", index=False)

    (raw / "cost_sheet.json").write_text(
        '{"gross_margin_on_goods": 0.22, "packaging_cost_per_order": 7.0, "night_store_cost_per_store_per_night_inr": 2300.0}',
        encoding="utf-8",
    )

    res = compute_python_unit_economics(processed_dir=proc, raw_dir=raw)
    assert res["summary"]["total_store_nights"] == 4
    assert res["summary"]["zero_order_store_nights"] == 3
    assert res["summary"]["total_night_store_cost"] == 9200.0
    # O1 net rev = 0.22*500 + 25 = 135; var_cm = 135 - 58 - 7 = 70; total night CM = 70 - 9200 = -9130
    assert res["summary"]["night_total_cm"] == -9130.0
