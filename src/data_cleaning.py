"""Reproducible data cleaning pipeline for Zippto Night Owl (Phase 2).

Handles all verified data-quality issues without altering raw files:
1. City spelling / alias / trailing-whitespace standardization.
2. Mixed UTC (legacy_pos) and IST (app) timestamp normalization to timezone-aware IST.
3. Duplicate order_id detection & removal (exact + cross-system duplicates).
   Retention rule: prefer 'app' (native IST) over 'legacy_pos' (UTC) when both exist,
   keeping deterministic order for identical pairs. Zero field conflicts exist across
   any duplicate pair after city & timestamp normalization.
4. Test-order exclusion (is_test == True / customer_id == 'C_TEST_QA').
5. Refund linkage: separate negative '-R' rows linked 1:1 to parent DELIVERED order_id.
6. Flagging (non-destructive) of orders where discount > gmv.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    AUDIT_DATA_DIR,
    CITY_CANONICAL_MAP,
    DATASET_START_DATE_IST,
    LAUNCH_DATE_IST,
    NIGHT_END_HOUR,
    NIGHT_START_HOUR,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    TEST_CUSTOMER_ID,
    TIMEZONE_IST,
)
from src.data_loader import load_all_raw

logger = logging.getLogger(__name__)


def standardize_cities(orders: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Map raw dirty city strings to the 4 canonical cities using verified mapping."""
    df = orders.copy()
    raw_city = df["city"].copy()
    df["city_raw"] = raw_city
    df["city"] = raw_city.map(CITY_CANONICAL_MAP)

    unmapped = df["city"].isna().sum()
    if unmapped > 0:
        bad_vals = raw_city[df["city"].isna()].unique().tolist()
        raise ValueError(f"Found {unmapped} rows with unmapped city values: {bad_vals}")

    changed_mask = raw_city != df["city"]
    audit = pd.DataFrame(
        {
            "issue_category": "city_standardization",
            "original_row_index": df.index[changed_mask],
            "order_id": df.loc[changed_mask, "order_id"].values,
            "original_value": raw_city[changed_mask].values,
            "corrected_value": df.loc[changed_mask, "city"].values,
            "action": "standardized",
            "reason": "Mapped casing, alias, or trailing-whitespace variant to canonical city name",
        }
    )
    return df, audit


def normalize_timestamps_to_ist(orders: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Convert mixed source_system timestamps into timezone-aware IST.

    - source_system == 'app': naive local IST ('YYYY-MM-DD HH:MM:SS')
    - source_system == 'legacy_pos': UTC ('YYYY-MM-DDTHH:MM:SSZ')
    """
    df = orders.copy()
    unknown_sys = ~df["source_system"].isin(["app", "legacy_pos"])
    if unknown_sys.any():
        bad_sys = df.loc[unknown_sys, "source_system"].unique().tolist()
        raise ValueError(f"Unexpected source_system values: {bad_sys}")

    df["created_at_raw"] = df["created_at"]
    df["is_raw_utc"] = df["source_system"] == "legacy_pos"

    ts_ist = pd.Series(pd.NaT, index=df.index, dtype=f"datetime64[ns, {TIMEZONE_IST}]")
    m_app = df["source_system"] == "app"
    m_leg = df["source_system"] == "legacy_pos"

    ts_ist.loc[m_app] = pd.to_datetime(
        df.loc[m_app, "created_at_raw"], format="%Y-%m-%d %H:%M:%S", errors="raise"
    ).dt.tz_localize(TIMEZONE_IST)

    ts_ist.loc[m_leg] = pd.to_datetime(
        df.loc[m_leg, "created_at_raw"], utc=True, errors="raise"
    ).dt.tz_convert(TIMEZONE_IST)

    if ts_ist.isna().any():
        raise ValueError(f"Failed to parse {ts_ist.isna().sum()} timestamps to IST.")

    df["created_at_ist"] = ts_ist
    df["order_date_ist"] = df["created_at_ist"].dt.strftime("%Y-%m-%d")
    df["hour_ist"] = df["created_at_ist"].dt.hour.astype(int)

    # Exact business definitions from questions.md
    launch_ts = pd.Timestamp(LAUNCH_DATE_IST, tz=TIMEZONE_IST)
    dataset_start = pd.Timestamp(DATASET_START_DATE_IST, tz=TIMEZONE_IST)
    df["is_night"] = (df["hour_ist"] >= NIGHT_START_HOUR) & (df["hour_ist"] < NIGHT_END_HOUR)
    df["since_launch"] = df["created_at_ist"] >= launch_ts
    df["week_num"] = ((df["created_at_ist"] - dataset_start).dt.days // 7) + 1

    # Audit UTC conversions (kept concise: summary counts recorded per row for legacy_pos)
    audit = pd.DataFrame(
        {
            "issue_category": "utc_timestamp_conversion",
            "original_row_index": df.index[m_leg],
            "order_id": df.loc[m_leg, "order_id"].values,
            "original_value": df.loc[m_leg, "created_at_raw"].values,
            "corrected_value": df.loc[m_leg, "created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S%z").values,
            "action": "converted_utc_to_ist",
            "reason": "source_system='legacy_pos' stamped in UTC (Z suffix); converted to Asia/Kolkata (+05:30)",
        }
    )
    return df, audit


def deduplicate_orders(orders: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deduplicate orders by order_id after city & timestamp normalization.

    Verifies zero conflicting business attributes across duplicate pairs.
    Retention priority: prefer 'app' (native IST) over 'legacy_pos' (UTC), then
    canonical raw city spelling, then original row index.
    """
    df = orders.copy()
    df["_raw_index"] = df.index
    df["_is_exact_dup"] = df.drop(
        columns=["city", "created_at_ist", "order_date_ist", "hour_ist", "is_night", "since_launch", "week_num", "is_raw_utc", "_raw_index"]
    ).duplicated(keep="first")

    # Verify zero business-field conflicts across duplicate order_ids
    dup_mask = df.duplicated(subset=["order_id"], keep=False)
    if dup_mask.any():
        conflict_cols = [
            "customer_id",
            "store_id",
            "rider_id",
            "city",
            "created_at_ist",
            "status",
            "gmv",
            "discount",
            "delivery_fee",
            "promo_code",
            "promised_minutes",
            "delivered_minutes",
            "is_test",
        ]
        n_uniq = df.loc[dup_mask].groupby("order_id")[conflict_cols].nunique(dropna=False)
        conflicts = (n_uniq > 1).sum()
        if (conflicts > 0).any():
            raise ValueError(f"Conflicting duplicate order_ids found:\n{conflicts[conflicts > 0]}")

    # Deterministic retention rule
    df["_src_rank"] = np.where(df["source_system"] == "app", 0, 1)
    df["_city_exact_rank"] = np.where(df["city_raw"] == df["city"], 0, 1)
    df_sorted = df.sort_values(
        by=["order_id", "_src_rank", "_city_exact_rank", "_raw_index"],
        kind="mergesort",
    )

    is_removed = df_sorted.duplicated(subset=["order_id"], keep="first")
    removed = df_sorted.loc[is_removed].copy()
    kept = df_sorted.loc[~is_removed].copy()

    audit = pd.DataFrame(
        {
            "issue_category": np.where(
                removed["_is_exact_dup"], "duplicate_order_exact", "duplicate_order_cross_system"
            ),
            "original_row_index": removed["_raw_index"].values,
            "order_id": removed["order_id"].values,
            "original_value": (
                removed["source_system"] + "|" + removed["city_raw"] + "|" + removed["created_at_raw"]
            ).values,
            "corrected_value": "",
            "action": "removed",
            "reason": np.where(
                removed["_is_exact_dup"],
                "Exact duplicate row sharing identical order_id and raw fields",
                "Cross-system or spelling-variant duplicate sharing identical order_id and normalized attributes",
            ),
        }
    )

    drop_cols = ["_raw_index", "_is_exact_dup", "_src_rank", "_city_exact_rank"]
    kept = kept.drop(columns=drop_cols).sort_index()
    return kept, audit


def remove_test_orders(orders: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Remove QA test orders identified by is_test == True or TEST_CUSTOMER_ID."""
    df = orders.copy()
    test_mask = df["is_test"].fillna(False) | (df["customer_id"] == TEST_CUSTOMER_ID)
    removed = df.loc[test_mask]
    kept = df.loc[~test_mask].copy()

    audit = pd.DataFrame(
        {
            "issue_category": "test_order",
            "original_row_index": removed.index,
            "order_id": removed["order_id"].values,
            "original_value": (removed["customer_id"] + "|" + removed["status"]).values,
            "corrected_value": "",
            "action": "removed",
            "reason": "QA test order flagged with is_test=True and customer_id=C_TEST_QA",
        }
    )
    return kept, audit


def link_refunds_to_delivered(orders_clean: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate DELIVERED orders and REFUNDED negative rows, linking refunds by parent order_id."""
    delivered = orders_clean[orders_clean["status"] == "DELIVERED"].copy()
    refunds = orders_clean[orders_clean["status"] == "REFUNDED"].copy()

    # Strip trailing '-R' suffix to link refund rows back to parent DELIVERED order_id
    refunds["orig_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)

    unmatched = ~refunds["orig_order_id"].isin(set(delivered["order_id"]))
    if unmatched.any():
        raise ValueError(f"Found {unmatched.sum()} refund rows with no matching DELIVERED order_id.")

    # Verify 1:1 refund per delivered order (aggregate defensively if ever >1)
    refund_agg = (
        refunds.groupby("orig_order_id", as_index=False)
        .agg(
            refund_order_id=("order_id", lambda s: ",".join(sorted(s))),
            refunded_gmv=("gmv", lambda s: float(s.abs().sum())),
            refund_count=("order_id", "count"),
            refund_created_at_ist=("created_at_ist", "min"),
        )
    )

    delivered = delivered.merge(
        refund_agg, left_on="order_id", right_on="orig_order_id", how="left"
    ).drop(columns=["orig_order_id"])

    delivered["refunded_gmv"] = delivered["refunded_gmv"].fillna(0.0).round(2)
    delivered["refund_count"] = delivered["refund_count"].fillna(0).astype(int)
    delivered["is_refunded"] = delivered["refund_count"] > 0
    delivered["net_gmv"] = (delivered["gmv"] - delivered["refunded_gmv"]).round(2)

    # Derived analytical flags on delivered orders
    delivered["on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]
    delivered["discount_exceeds_gmv"] = delivered["discount"] > delivered["gmv"]

    # Enrich refunds with parent order attributes for transparent attribution checks
    parent_cols = delivered[
        ["order_id", "created_at_ist", "order_date_ist", "hour_ist", "is_night", "since_launch", "week_num", "city", "gmv"]
    ].rename(
        columns={
            "order_id": "orig_order_id",
            "created_at_ist": "parent_created_at_ist",
            "order_date_ist": "parent_order_date_ist",
            "hour_ist": "parent_hour_ist",
            "is_night": "parent_is_night",
            "since_launch": "parent_since_launch",
            "week_num": "parent_week_num",
            "city": "parent_city",
            "gmv": "parent_gmv",
        }
    )
    refunds = refunds.merge(parent_cols, on="orig_order_id", how="left")
    refunds["refunded_gmv_abs"] = refunds["gmv"].abs().round(2)

    return delivered, refunds


def run_cleaning_pipeline(
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
    audit_dir: Path = AUDIT_DATA_DIR,
    save_outputs: bool = True,
) -> dict[str, Any]:
    """Execute the full Phase 2 cleaning pipeline and return cleaned tables + summary."""
    raw = load_all_raw(raw_dir)
    orders_raw = raw["orders"]
    raw_row_count = len(orders_raw)
    raw_exact_dup_count = int(orders_raw.duplicated().sum())
    raw_utc_count = int((orders_raw["source_system"] == "legacy_pos").sum())
    raw_ist_count = int((orders_raw["source_system"] == "app").sum())

    # Step 1: City standardization
    orders_step1, audit_city = standardize_cities(orders_raw)

    # Step 2: Mixed UTC/IST timestamp normalization
    orders_step2, audit_tz = normalize_timestamps_to_ist(orders_step1)

    # Step 3: Deduplication by order_id (exact + cross-system)
    orders_step3, audit_dup = deduplicate_orders(orders_step2)

    # Step 4: Test order removal
    orders_step4, audit_test = remove_test_orders(orders_step3)

    # Step 5: Link refunds to delivered orders (without treating refunds as independent orders)
    delivered_clean, refunds_clean = link_refunds_to_delivered(orders_step4)
    cancelled_clean = orders_step4[orders_step4["status"] == "CANCELLED"].copy()

    # Non-destructive flag audit for discount > gmv
    disc_flag_mask = delivered_clean["discount_exceeds_gmv"]
    audit_disc = pd.DataFrame(
        {
            "issue_category": "discount_exceeds_gmv_flag",
            "original_row_index": delivered_clean.index[disc_flag_mask],
            "order_id": delivered_clean.loc[disc_flag_mask, "order_id"].values,
            "original_value": (
                "gmv=" + delivered_clean.loc[disc_flag_mask, "gmv"].astype(str)
                + "|disc=" + delivered_clean.loc[disc_flag_mask, "discount"].astype(str)
            ).values,
            "corrected_value": "flagged_retained",
            "action": "flagged",
            "reason": "Promotional flat discount exceeds small basket GMV; retained for transparency, handled in unit economics",
        }
    )

    # Combine full audit log (note: utc_timestamp_conversion is 102,224 rows)
    audit_full = pd.concat(
        [audit_dup, audit_test, audit_city, audit_disc, audit_tz],
        ignore_index=True,
    )

    summary = {
        "raw_order_rows": raw_row_count,
        "raw_unique_order_ids": int(orders_raw["order_id"].nunique()),
        "raw_exact_duplicate_rows": raw_exact_dup_count,
        "raw_utc_rows": raw_utc_count,
        "raw_ist_rows": raw_ist_count,
        "city_rows_standardized": len(audit_city),
        "duplicate_rows_removed_total": len(audit_dup),
        "duplicate_rows_removed_exact": int((audit_dup["issue_category"] == "duplicate_order_exact").sum()),
        "duplicate_rows_removed_cross_system": int((audit_dup["issue_category"] == "duplicate_order_cross_system").sum()),
        "duplicate_test_rows_removed_in_dedup": int(orders_step2.loc[audit_dup["original_row_index"], "is_test"].sum()),
        "test_rows_removed_after_dedup": len(audit_test),
        "cleaned_all_unique_rows": len(orders_step4),
        "cleaned_delivered_orders": len(delivered_clean),
        "cleaned_cancelled_orders": len(cancelled_clean),
        "cleaned_refund_rows": len(refunds_clean),
        "discount_exceeds_gmv_count": int(disc_flag_mask.sum()),
        "delivered_since_launch": int(delivered_clean["since_launch"].sum()),
        "delivered_night_since_launch": int((delivered_clean["since_launch"] & delivered_clean["is_night"]).sum()),
        "delivered_day_since_launch": int((delivered_clean["since_launch"] & ~delivered_clean["is_night"]).sum()),
    }

    if save_outputs:
        processed_dir.mkdir(parents=True, exist_ok=True)
        audit_dir.mkdir(parents=True, exist_ok=True)

        # Format ISO strings with explicit +05:30 offset for portable CSV/SQL storage
        def _fmt_ist(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
            out = df.copy()
            for c in cols:
                if c in out.columns and pd.api.types.is_datetime64_any_dtype(out[c]):
                    out[c] = out[c].dt.strftime("%Y-%m-%d %H:%M:%S+05:30")
            return out

        _fmt_ist(orders_step4, ["created_at_ist"]).to_csv(
            processed_dir / "orders_clean_all.csv", index=False
        )
        _fmt_ist(delivered_clean, ["created_at_ist", "refund_created_at_ist"]).to_csv(
            processed_dir / "orders_delivered_clean.csv", index=False
        )
        _fmt_ist(refunds_clean, ["created_at_ist", "parent_created_at_ist"]).to_csv(
            processed_dir / "orders_refunds_clean.csv", index=False
        )
        _fmt_ist(cancelled_clean, ["created_at_ist"]).to_csv(
            processed_dir / "orders_cancelled_clean.csv", index=False
        )

        # Clean copies of dimensions and cost lookup
        raw["customers"].to_csv(processed_dir / "customers_clean.csv", index=False)
        raw["stores"].to_csv(processed_dir / "stores_clean.csv", index=False)
        raw["riders"].to_csv(processed_dir / "riders_clean.csv", index=False)
        raw["experiment_assignment"].to_csv(processed_dir / "experiment_assignment_clean.csv", index=False)
        raw["cost_rider_by_hour"].to_csv(processed_dir / "cost_rider_by_hour_clean.csv", index=False)

        # Full audit log
        audit_full.to_csv(audit_dir / "data_quality_audit.csv", index=False)

    return {
        "orders_clean_all": orders_step4,
        "orders_delivered_clean": delivered_clean,
        "orders_refunds_clean": refunds_clean,
        "orders_cancelled_clean": cancelled_clean,
        "customers": raw["customers"],
        "stores": raw["stores"],
        "riders": raw["riders"],
        "experiment_assignment": raw["experiment_assignment"],
        "cost_rider_by_hour": raw["cost_rider_by_hour"],
        "cost_sheet": raw["cost_sheet"],
        "audit": audit_full,
        "summary": summary,
    }


if __name__ == "__main__":
    result = run_cleaning_pipeline(save_outputs=True)
    for k, v in result["summary"].items():
        print(f"{k}: {v:,}")
