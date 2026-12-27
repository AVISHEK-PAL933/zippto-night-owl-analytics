"""Automated tests for Phase 6 Streamlit dashboard data layer, all 4 hour bands, 8+ bucket, and AppTest."""

import pytest

from dashboard.data_service import (
    ALL_HOUR_BANDS,
    HOUR_BAND_CORE_DAY,
    HOUR_BAND_EARLY_DAY,
    HOUR_BAND_NIGHT,
    compute_kpis,
    filter_dashboard_data,
    load_dashboard_bundle,
)


@pytest.fixture(scope="module")
def bundle():
    return load_dashboard_bundle()


def test_dashboard_matches_analytical_database_all_16_weeks(bundle):
    all_slice = filter_dashboard_data(bundle, weeks=(1, 16))
    kpis = compute_kpis(all_slice)
    assert kpis["total_orders"] == 316981
    assert len(ALL_HOUR_BANDS) == 4


def test_dashboard_matches_since_launch_database_metrics(bundle):
    sl_slice = filter_dashboard_data(bundle, weeks=(9, 16))
    kpis = compute_kpis(sl_slice)
    assert kpis["total_orders"] == 173726
    assert kpis["night_orders"] == 29343
    assert kpis["day_orders"] == 144383
    assert round(kpis["night_share_pct"], 4) == 16.8904
    assert round(kpis["aov"], 2) == 558.37
    assert round(kpis["cm_per_order"], 2) == 77.13
    assert round(kpis["on_time_pct"], 2) == 68.90
    assert round(kpis["night_aov"], 2) == 475.08
    assert round(kpis["day_aov"], 2) == 575.30
    assert round(kpis["night_cm_per_order"], 2) == -21.52
    assert round(kpis["day_cm_per_order"], 2) == 97.17
    assert round(kpis["night_repeat_pct"], 4) == 85.7159
    assert kpis["night_customers_1plus"] == 8968
    assert kpis["night_customers_2plus"] == 7687
    assert kpis["night_store_cost"] == 2060800.0
    assert kpis["store_nights"] == 896
    assert kpis["zero_order_store_nights"] == 0


def test_page4_customer_frequency_buckets_include_143_eight_plus(bundle):
    sl_orders = filter_dashboard_data(bundle, weeks=(9, 16))["orders"]
    night_df = sl_orders[sl_orders["is_night"]]
    cust_cnt = night_df.groupby("customer_id")["order_id"].nunique()
    bucket_order = ["1", "2", "3", "4", "5", "6", "7", "8+"]
    binned = cust_cnt.map(lambda x: "8+" if x >= 8 else str(int(x)))
    counts = binned.value_counts().reindex(bucket_order, fill_value=0)
    assert int(counts["8+"]) == 143
    assert int(counts.sum()) == 8968


def test_every_interactive_filter_updates_kpis(bundle):
    # 1. City filter: Hyderabad only since launch
    hyd = compute_kpis(filter_dashboard_data(bundle, cities=["Hyderabad"], weeks=(9, 16)))
    assert round(hyd["net_gmv"], 2) == 16815852.52
    assert round(hyd["night_cm_per_order"], 2) == -52.14
    assert hyd["night_store_cost"] == 515200.0

    # 2. Hour-band filter: Early Day (04:00-05:59) has 0 orders; Night has 29,343; Core Day has 129,727
    early_day = compute_kpis(filter_dashboard_data(bundle, hour_bands=[HOUR_BAND_EARLY_DAY], weeks=(9, 16)))
    assert early_day["total_orders"] == 0
    assert early_day["night_store_cost"] == 0.0

    night_only = compute_kpis(filter_dashboard_data(bundle, hour_bands=[HOUR_BAND_NIGHT], weeks=(9, 16)))
    assert night_only["total_orders"] == 29343

    day_only = compute_kpis(filter_dashboard_data(bundle, hour_bands=[HOUR_BAND_CORE_DAY], weeks=(9, 16)))
    assert day_only["total_orders"] == 129727
    assert round(day_only["cm_per_order"], 2) == 97.98

    # 3. Week filter: Single week W16
    w16 = compute_kpis(filter_dashboard_data(bundle, weeks=(16, 16)))
    assert w16["night_orders"] == 1777 + 1761
    assert w16["store_nights"] == 16 * 7

    # 4. Experiment group filter: Free Delivery vs Control
    fd = compute_kpis(filter_dashboard_data(bundle, hour_bands=[HOUR_BAND_NIGHT], weeks=(9, 16), exp_groups=["free_delivery"]))
    ctrl = compute_kpis(filter_dashboard_data(bundle, hour_bands=[HOUR_BAND_NIGHT], weeks=(9, 16), exp_groups=["control"]))
    assert fd["night_orders"] == 15754
    assert ctrl["night_orders"] == 13589
    assert abs((fd["night_store_cost"] + ctrl["night_store_cost"]) - 2060800.0) < 0.05


def test_all_7_streamlit_pages_render_without_exception():
    from streamlit.testing.v1 import AppTest

    pages = [
        "1. Executive Overview",
        "2. Night vs Day Analysis",
        "3. City & Store Performance",
        "4. Customer Analytics",
        "5. Experiment Analysis",
        "6. Unit Economics (CFO View)",
        "7. Forecast & Ask the Data",
    ]

    at = AppTest.from_file("dashboard/app.py", default_timeout=45).run()
    assert not at.exception, f"Initial page exception: {at.exception}"

    # 1. Default Since-Launch view across all 7 pages
    for page_label in pages:
        at.sidebar.radio[0].set_value(page_label).run()
        assert not at.exception, f"Exception on {page_label} (default filters): {at.exception}"

    # 2. Switch Observation Window Preset to 'All 16 Weeks (Weeks 1–16)' and filter City=['Hyderabad'], Arm=['control']
    at.sidebar.selectbox[0].set_value("All 16 Weeks (Weeks 1–16)").run()
    at.sidebar.multiselect[0].set_value(["Hyderabad"]).run()
    at.sidebar.multiselect[2].set_value(["control"]).run()
    for page_label in pages:
        at.sidebar.radio[0].set_value(page_label).run()
        assert not at.exception, f"Exception on {page_label} (Hyderabad + All 16w + control): {at.exception}"

    # 3. Deselect Night hour band (Day-only slice -> 0 night orders) and verify Page 4 & Page 6 handle 0 night orders cleanly
    at.sidebar.multiselect[1].set_value(["06:00-21:59 Core Day"]).run()
    for page_label in ["2. Night vs Day Analysis", "3. City & Store Performance", "4. Customer Analytics", "6. Unit Economics (CFO View)"]:
        at.sidebar.radio[0].set_value(page_label).run()
        assert not at.exception, f"Exception on {page_label} (Core Day only, 0 night orders): {at.exception}"

    # 4. Select ONLY '04:00-05:59 Early Day' (0 orders slice) and verify graceful info message without crash
    at.sidebar.multiselect[1].set_value(["04:00-05:59 Early Day"]).run()
    at.sidebar.radio[0].set_value("1. Executive Overview").run()
    assert not at.exception, f"Exception on 0-order Early Day slice: {at.exception}"


def test_pdf_deliverables_exist_and_cfo_memo_is_one_page():
    import fitz
    from src.config import REPORTS_DIR

    final_pdf = REPORTS_DIR / "Zippto_Final_Report.pdf"
    memo_pdf = REPORTS_DIR / "CFO_Memo.pdf"
    assert final_pdf.exists() and final_pdf.stat().st_size > 10_000
    assert memo_pdf.exists() and memo_pdf.stat().st_size > 2_000

    with fitz.open(final_pdf) as doc_final:
        assert len(doc_final) >= 4
    with fitz.open(memo_pdf) as doc_memo:
        assert len(doc_memo) == 1, f"CFO Memo must be 1 page, got {len(doc_memo)}"
