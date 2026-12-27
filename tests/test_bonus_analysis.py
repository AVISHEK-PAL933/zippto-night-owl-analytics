"""Tests for Phase 8 Bonus Analyses (Observational daytime behaviour, 4-week forecast, safe Ask-the-Data)."""

from pathlib import Path

from src.bonus_analysis import (
    PREDEFINED_ASK_QUERIES,
    analyze_daytime_behaviour_of_night_customers,
    answer_natural_language_question,
    forecast_night_demand_4_weeks,
)


def test_bonus_a_daytime_behaviour():
    res = analyze_daytime_behaviour_of_night_customers()
    tbl = res["cohort_table"]
    assert len(tbl) == 2
    assert tbl["customers"].sum() == 42000
    assert abs(res["night_orders_per_adopter"] - (29343 / 8968)) < 1e-3


def test_bonus_b_four_week_forecast():
    res = forecast_night_demand_4_weeks()
    assert res["dataset_cutoff_date"] == "2026-11-22"
    assert len(res["historical_daily"]) == 56
    assert len(res["future_daily_28d"]) == 28
    assert len(res["future_weekly_4w"]) == 4
    assert res["future_daily_28d"]["date"].min() == "2026-11-23"
    assert res["future_daily_28d"]["date"].max() == "2026-12-20"
    assert res["holdout_pi_coverage_pct"] >= 85.0
    vm = res["validation_metrics"]
    assert len(vm) == 3
    assert (vm["val_mae_orders"] > 0).all()
    assert (vm["val_wape_pct"] > 0).all() and (vm["val_wape_pct"] < 10.0).all()


def test_bonus_c_safe_ask_the_data_formatting_and_guards():
    assert len(PREDEFINED_ASK_QUERIES) >= 9

    # 1. Q1 formatting with thousand separator ('316,981')
    q1 = answer_natural_language_question("How many total delivered orders exist after cleaning?")
    assert q1["status"] == "ok"
    assert int(q1["result_df"].iloc[0, 0]) == 316981
    assert q1["formatted_df"].iloc[0, 0] == "316,981"

    # 2. Worst city / store margin query routing
    q7 = answer_natural_language_question("Which city has the worst night contribution margin?")
    assert q7["status"] == "ok"
    assert len(q7["result_df"]) == 16

    # 3. Empty input validation
    empty = answer_natural_language_question("   ")
    assert empty["status"] == "empty"
    assert empty["result_df"].empty

    # 4. Unrecognized question & SQL injection attempt blocked cleanly (no silent fallback to Q1!)
    unk = answer_natural_language_question("What is the weather in Tokyo tomorrow?")
    assert unk["status"] == "unrecognized"
    assert unk["result_df"].empty

    inj = answer_natural_language_question("DROP TABLE orders_delivered; SELECT * FROM sqlite_master;")
    assert inj["status"] == "unrecognized"
    assert "DROP TABLE" not in inj["sql"]
    assert inj["result_df"].empty

    # 5. Read-only database error handling
    err = answer_natural_language_question("How many total delivered orders?", db_path=Path("nonexistent_dir/no.db"))
    assert err["status"] == "db_error"
