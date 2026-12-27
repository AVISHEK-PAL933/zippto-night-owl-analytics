"""Automated validation checks for Phase 2 cleaned datasets."""

from __future__ import annotations

from typing import Any

import pandas as pd

from src.config import CANONICAL_CITIES, LAUNCH_DATE_IST, NIGHT_END_HOUR, NIGHT_START_HOUR, TIMEZONE_IST


def validate_cleaned_data(pipeline_result: dict[str, Any]) -> dict[str, bool]:
    """Run automated data-quality & integrity checks on cleaned outputs.

    Raises AssertionError only when called with strict=True; returns dict of pass/fail flags.
    """
    delivered = pipeline_result["orders_delivered_clean"]
    refunds = pipeline_result["orders_refunds_clean"]
    all_clean = pipeline_result["orders_clean_all"]
    customers = pipeline_result["customers"]
    stores = pipeline_result["stores"]
    riders = pipeline_result["riders"]
    exp = pipeline_result["experiment_assignment"]

    launch_ts = pd.Timestamp(LAUNCH_DATE_IST, tz=TIMEZONE_IST)

    checks = {
        "no_duplicate_order_ids_all": all_clean["order_id"].is_unique,
        "no_duplicate_order_ids_delivered": delivered["order_id"].is_unique,
        "no_duplicate_order_ids_refunds": refunds["order_id"].is_unique,
        "only_canonical_cities_all": set(all_clean["city"].unique()).issubset(set(CANONICAL_CITIES)),
        "only_canonical_cities_delivered": set(delivered["city"].unique()).issubset(set(CANONICAL_CITIES)),
        "only_delivered_status": set(delivered["status"].unique()) == {"DELIVERED"},
        "no_test_orders_in_all": (not all_clean["is_test"].any()) and (not (all_clean["customer_id"] == "C_TEST_QA").any()),
        "no_test_orders_in_delivered": (not delivered["is_test"].any()) and (not (delivered["customer_id"] == "C_TEST_QA").any()),
        "no_negative_gmv_in_delivered": bool((delivered["gmv"] > 0).all()),
        "all_refunds_negative_gmv": bool((refunds["gmv"] < 0).all()),
        "all_refunds_matched_to_delivered": bool(refunds["orig_order_id"].isin(set(delivered["order_id"])).all()),
        "no_null_critical_fields_delivered": bool(
            delivered[
                [
                    "order_id",
                    "customer_id",
                    "store_id",
                    "rider_id",
                    "city",
                    "created_at_ist",
                    "gmv",
                    "discount",
                    "delivery_fee",
                    "promised_minutes",
                    "delivered_minutes",
                ]
            ]
            .notna()
            .all()
            .all()
        ),
        "ist_timezone_aware": str(delivered["created_at_ist"].dt.tz) == TIMEZONE_IST,
        "night_flag_matches_ist_hour": bool(
            (
                delivered["is_night"]
                == ((delivered["hour_ist"] >= NIGHT_START_HOUR) & (delivered["hour_ist"] < NIGHT_END_HOUR))
            ).all()
        ),
        "since_launch_flag_matches_ts": bool((delivered["since_launch"] == (delivered["created_at_ist"] >= launch_ts)).all()),
        "no_night_orders_pre_launch": bool((~delivered.loc[~delivered["since_launch"], "is_night"]).all()),
        "fk_customers_valid": bool(delivered["customer_id"].isin(set(customers["customer_id"])).all()),
        "fk_stores_valid": bool(delivered["store_id"].isin(set(stores["store_id"])).all()),
        "fk_riders_valid": bool(delivered["rider_id"].isin(set(riders["rider_id"])).all()),
        "fk_experiment_valid": bool(delivered["customer_id"].isin(set(exp["customer_id"])).all()),
        "refund_total_reconciles": bool(
            abs(delivered["refunded_gmv"].sum() - refunds["refunded_gmv_abs"].sum()) < 0.05
        ),
        "city_matches_store_dim": bool(
            (
                delivered.merge(stores[["store_id", "city"]], on="store_id", suffixes=("", "_s"))
                .eval("city == city_s")
                .all()
            )
        ),
    }
    return checks


if __name__ == "__main__":
    from src.data_cleaning import run_cleaning_pipeline

    res = run_cleaning_pipeline(save_outputs=False)
    checks = validate_cleaned_data(res)
    for name, passed in checks.items():
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {name}")
    failed = [k for k, v in checks.items() if not v]
    if failed:
        raise SystemExit(f"Validation failed: {failed}")
    print(f"\nAll {len(checks)} validation checks PASSED.")
