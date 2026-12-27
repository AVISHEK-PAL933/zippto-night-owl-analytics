"""Unit and integration tests for Phase 2 data cleaning & validation."""

import pandas as pd
import pytest

from src.data_cleaning import (
    deduplicate_orders,
    normalize_timestamps_to_ist,
    remove_test_orders,
    run_cleaning_pipeline,
    standardize_cities,
)
from src.data_validation import validate_cleaned_data


@pytest.fixture(scope="module")
def pipeline_result():
    return run_cleaning_pipeline(save_outputs=False)


def test_all_validation_checks_pass(pipeline_result):
    checks = validate_cleaned_data(pipeline_result)
    failed = [name for name, ok in checks.items() if not ok]
    assert not failed, f"Failed validation checks: {failed}"


def test_exact_cleaning_counts(pipeline_result):
    s = pipeline_result["summary"]
    assert s["raw_order_rows"] == 340249
    assert s["raw_unique_order_ids"] == 336547
    assert s["raw_utc_rows"] == 102224
    assert s["duplicate_rows_removed_total"] == 3702
    assert s["cleaned_delivered_orders"] == 316981
    assert s["cleaned_refund_rows"] == 10005


def test_city_standardization_unit():
    df = pd.DataFrame(
        {
            "order_id": ["O1", "O2", "O3", "O4"],
            "city": ["BLR", "bengaluru ", "Bombay", "Hyd"],
        }
    )
    out, audit = standardize_cities(df)
    assert out["city"].tolist() == ["Bengaluru", "Bengaluru", "Mumbai", "Hyderabad"]
    assert len(audit) == 4


def test_timestamp_normalization_unit():
    df = pd.DataFrame(
        {
            "order_id": ["O1", "O2"],
            "source_system": ["app", "legacy_pos"],
            "created_at": ["2026-10-01 01:30:00", "2026-09-30T20:00:00Z"],
        }
    )
    out, audit = normalize_timestamps_to_ist(df)
    assert out.loc[0, "hour_ist"] == 1
    assert out.loc[1, "hour_ist"] == 1
    assert bool(out.loc[0, "is_night"]) is True
    assert bool(out.loc[1, "is_night"]) is True
    assert len(audit) == 1


def test_cross_system_dedup_prefers_app():
    df = pd.DataFrame(
        {
            "order_id": ["O1", "O1"],
            "customer_id": ["C1", "C1"],
            "store_id": ["SBEN00", "SBEN00"],
            "rider_id": ["RBEN000", "RBEN000"],
            "city": ["BLR", "Bengaluru"],
            "source_system": ["legacy_pos", "app"],
            "created_at": ["2026-09-30T20:00:00Z", "2026-10-01 01:30:00"],
            "status": ["DELIVERED", "DELIVERED"],
            "gmv": [500.0, 500.0],
            "discount": [0.0, 0.0],
            "delivery_fee": [15.0, 15.0],
            "promo_code": [None, None],
            "promised_minutes": [10, 10],
            "delivered_minutes": [9.0, 9.0],
            "is_test": [False, False],
        }
    )
    df, _ = standardize_cities(df)
    df, _ = normalize_timestamps_to_ist(df)
    kept, audit = deduplicate_orders(df)
    assert len(kept) == 1
    assert kept.iloc[0]["source_system"] == "app"
    assert len(audit) == 1


def test_remove_test_orders_unit():
    df = pd.DataFrame(
        {
            "order_id": ["O1", "O2"],
            "customer_id": ["C000001", "C_TEST_QA"],
            "status": ["DELIVERED", "DELIVERED"],
            "is_test": [False, True],
        }
    )
    kept, audit = remove_test_orders(df)
    assert kept["order_id"].tolist() == ["O1"]
    assert len(audit) == 1


def test_utc_to_ist_midnight_and_launch_boundaries():
    """Verify exact UTC->IST boundary transitions at 00:00 IST, 04:00 IST, and 28 Sep 2026 launch."""
    df = pd.DataFrame(
        {
            "order_id": ["O_PRE_LAST", "O_LAUNCH_00", "O_NIGHT_END", "O_DAY_04"],
            "source_system": ["legacy_pos", "legacy_pos", "legacy_pos", "legacy_pos"],
            "created_at": [
                "2026-09-27T18:29:59Z",  # 2026-09-27 23:59:59 IST -> pre-launch, Day (hour 23)
                "2026-09-27T18:30:00Z",  # 2026-09-28 00:00:00 IST -> since-launch, Night (hour 0)
                "2026-09-27T22:29:59Z",  # 2026-09-28 03:59:59 IST -> since-launch, Night (hour 3)
                "2026-09-27T22:30:00Z",  # 2026-09-28 04:00:00 IST -> since-launch, Day (hour 4)
            ],
        }
    )
    out, _ = normalize_timestamps_to_ist(df)
    assert out["hour_ist"].tolist() == [23, 0, 3, 4]
    assert out["is_night"].tolist() == [False, True, True, False]
    assert out["since_launch"].tolist() == [False, True, True, True]
