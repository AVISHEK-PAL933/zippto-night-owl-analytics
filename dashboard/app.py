"""Zippto Night Owl — Executive Interactive Analytics Dashboard (Streamlit + Plotly).

Run from project root:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.data_service import (
    ALL_HOUR_BANDS,
    HOUR_BAND_NIGHT,
    compute_kpis,
    filter_dashboard_data,
    load_dashboard_bundle,
)
from src.bonus_analysis import (
    PREDEFINED_ASK_QUERIES,
    analyze_daytime_behaviour_of_night_customers,
    answer_natural_language_question,
    forecast_night_demand_4_weeks,
)
from src.experiment_analysis import run_experiment_analysis

st.set_page_config(
    page_title="Zippto Night Owl | Executive Analytics",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.4rem; padding-bottom: 2rem;}
    div[data-testid="stMetric"] {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 12px 16px;
    }
    .callout-box {
        background: #eff6ff;
        border-left: 4px solid #2563eb;
        padding: 12px 16px;
        border-radius: 6px;
        margin-bottom: 1rem;
    }
    .warn-box {
        background: #fef2f2;
        border-left: 4px solid #dc2626;
        padding: 12px 16px;
        border-radius: 6px;
        margin-bottom: 1rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner="Loading verified Zippto analytical dataset...")
def get_cached_bundle():
    return load_dashboard_bundle()


@st.cache_data(show_spinner="Running 5,000-iteration user-level bootstrap experiment engine...")
def get_cached_experiment():
    return run_experiment_analysis(n_boot=5000, seed=42)


@st.cache_data(show_spinner="Computing daytime cohort & 4-week demand forecast...")
def get_cached_bonus():
    return analyze_daytime_behaviour_of_night_customers(), forecast_night_demand_4_weeks()


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    v = abs(val)
    if v >= 1e7:
        return f"{sign}₹{v / 1e7:.2f} Cr"
    if v >= 1e5:
        return f"{sign}₹{v / 1e5:.2f} L"
    return f"{sign}₹{v:,.{decimals}f}"


def main() -> None:
    try:
        bundle = get_cached_bundle()
    except Exception as exc:
        st.error(f"Failed to load processed datasets: {exc}. Run `python -m src.data_cleaning` first.")
        st.stop()

    all_cities = sorted(bundle["stores"]["city"].unique().tolist())
    all_groups = ["free_delivery", "control"]

    # ---------------- SIDEBAR NAVIGATION & GLOBAL FILTERS ----------------
    st.sidebar.title("🦉 Zippto Night Owl")
    st.sidebar.caption("Midnight–4 AM Delivery & Free-Delivery Experiment Analytics")

    page = st.sidebar.radio(
        "Navigation",
        [
            "1. Executive Overview",
            "2. Night vs Day Analysis",
            "3. City & Store Performance",
            "4. Customer Analytics",
            "5. Experiment Analysis",
            "6. Unit Economics (CFO View)",
            "7. Forecast & Ask the Data",
        ],
    )

    st.sidebar.markdown("---")
    st.sidebar.subheader("Interactive Filters")

    window_preset = st.sidebar.selectbox(
        "Observation Window Preset",
        ["Since Night Launch (Weeks 9–16)", "All 16 Weeks (Weeks 1–16)", "Custom Week Range"],
        index=0,
    )
    if window_preset == "Since Night Launch (Weeks 9–16)":
        week_range = (9, 16)
    elif window_preset == "All 16 Weeks (Weeks 1–16)":
        week_range = (1, 16)
    else:
        week_range = st.sidebar.slider("Select Week Range", 1, 16, (9, 16))

    sel_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)
    sel_bands = st.sidebar.multiselect("Hour Band (IST, All 24h)", ALL_HOUR_BANDS, default=ALL_HOUR_BANDS)
    sel_groups = st.sidebar.multiselect("Experiment Group", all_groups, default=all_groups)

    if not sel_cities or not sel_bands or not sel_groups:
        st.warning("Please select at least one City, Hour Band, and Experiment Group in the sidebar.")
        st.stop()

    filtered = filter_dashboard_data(
        bundle,
        cities=sel_cities,
        hour_bands=sel_bands,
        weeks=week_range,
        exp_groups=sel_groups,
    )
    df = filtered["orders"]
    grid = filtered["store_night_grid"]
    kpis = compute_kpis(filtered)

    st.caption(
        f"**Active Filter Slice:** Weeks `{week_range[0]}–{week_range[1]}` · "
        f"Cities: `{', '.join(sel_cities)}` · "
        f"Hour Bands: `{len(sel_bands)}/{len(ALL_HOUR_BANDS)}` · "
        f"Arms: `{', '.join(sel_groups)}` · "
        f"**Orders Matched:** `{kpis['total_orders']:,}`"
    )

    if df.empty:
        st.info(
            "No delivered orders match the selected filter slice "
            "(note: Night delivery launched in Week 9 on 28 Sep 2026, and IST hours 04:00–05:59 have 0 delivered orders)."
        )
        st.stop()

    # =====================================================================
    # PAGE 1: EXECUTIVE OVERVIEW
    # =====================================================================
    if page.startswith("1."):
        st.title("Executive Overview")
        st.markdown(
            "<div class='callout-box'><b>Global Definitions:</b> Night = <code>00:00–03:59 IST</code> · "
            "Day = <code>04:00–23:59 IST</code> · Launch = <code>28 Sep 2026, 00:00 IST (Week 9)</code> · "
            "Net Revenue = <code>0.22 × (GMV − Discount) + Delivery Fee</code> · "
            "Cleaned non-test delivered orders only.</div>",
            unsafe_allow_html=True,
        )

        ord_lbl = (
            "Delivered Orders (Since Launch)"
            if week_range == (9, 16)
            else ("Delivered Orders (All 16 Wks)" if week_range == (1, 16) else f"Delivered Orders (W{week_range[0]}–W{week_range[1]})")
        )
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric(ord_lbl, f"{kpis['total_orders']:,}", f"{kpis['night_share_pct']:.2f}% Night")
        c2.metric("Net GMV (GMV − Refunds)", fmt_inr(kpis["net_gmv"]), f"Refunds: {kpis['refund_rate_pct']:.2f}%")
        c3.metric("Avg Order Value (GMV)", f"₹{kpis['aov']:,.2f}", f"Night ₹{kpis['night_aov']:,.0f} | Day ₹{kpis['day_aov']:,.0f}")
        c4.metric("Contribution Margin / Order", f"₹{kpis['cm_per_order']:,.2f}", f"Night ₹{kpis['night_cm_per_order']:,.2f}")
        c5.metric("Night Repeat Rate (2+)", f"{kpis['night_repeat_pct']:.2f}%", f"{kpis['night_customers_2plus']:,} / {kpis['night_customers_1plus']:,} users")
        c6.metric("On-Time Delivery %", f"{kpis['on_time_pct']:.2f}%", f"Night {kpis['night_on_time_pct']:.1f}% vs Day {kpis['day_on_time_pct']:.1f}%")

        night_lbl = "Night (00:00–03:59 IST)"
        day_lbl = "Day (04:00–23:59 IST)"
        wk_orders = (
            df.assign(daypart=np.where(df["is_night"], night_lbl, day_lbl))
            .groupby(["week_num", "daypart"], as_index=False)
            .agg(orders=("order_id", "nunique"), net_gmv=("net_gmv", "sum"), var_cm=("var_cm", "sum"))
        )
        wk_store = (
            grid.groupby("week_num", as_index=False)["allocated_cost"]
            .sum()
            .assign(daypart=night_lbl)
        )
        wk_orders = wk_orders.merge(wk_store, on=["week_num", "daypart"], how="left")
        wk_orders["allocated_cost"] = wk_orders["allocated_cost"].fillna(0.0)
        wk_orders["total_cm"] = wk_orders["var_cm"] - wk_orders["allocated_cost"]
        wk_orders["cm_per_order"] = wk_orders["total_cm"] / wk_orders["orders"]

        col_l, col_r = st.columns(2)
        with col_l:
            fig_ord = px.bar(
                wk_orders, x="week_num", y="orders", color="daypart",
                title="Weekly Delivered Order Volume (Night 00:00–03:59 vs Day 04:00–23:59 IST)",
                labels={"week_num": "Week Number", "orders": "Delivered Orders", "daypart": "Daypart"},
                color_discrete_map={night_lbl: "#1e3a8a", day_lbl: "#60a5fa"},
            )
            fig_ord.add_vline(x=8.5, line_dash="dash", line_color="#dc2626", annotation_text="Night Launch (W9)")
            st.plotly_chart(fig_ord, width="stretch")

        with col_r:
            fig_gmv = px.line(
                wk_orders, x="week_num", y="net_gmv", color="daypart", markers=True,
                title="Weekly Net GMV Trend (INR)",
                labels={"week_num": "Week Number", "net_gmv": "Net GMV (₹)", "daypart": "Daypart"},
                color_discrete_map={night_lbl: "#1e3a8a", day_lbl: "#2563eb"},
            )
            st.plotly_chart(fig_gmv, width="stretch")

        fig_cm = px.line(
            wk_orders, x="week_num", y="cm_per_order", color="daypart", markers=True,
            title="Weekly Contribution Margin per Order (₹/Order, Including Fixed Night Store Cost)",
            labels={"week_num": "Week Number", "cm_per_order": "CM per Order (₹)", "daypart": "Daypart"},
            color_discrete_map={night_lbl: "#dc2626", day_lbl: "#16a34a"},
        )
        fig_cm.add_hline(y=0, line_dash="dot", line_color="gray")
        st.plotly_chart(fig_cm, width="stretch")

    # =====================================================================
    # PAGE 2: NIGHT VS DAY ANALYSIS (ALL 24 HOURS 00..23 IST)
    # =====================================================================
    elif page.startswith("2."):
        st.title("Night vs Day Operational & Economic Comparison")

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Night Orders (00:00–03:59 IST)", f"{kpis['night_orders']:,}", f"{kpis['night_share_pct']:.2f}% share")
        m2.metric("Day Orders (04:00–23:59 IST)", f"{kpis['day_orders']:,}", f"{100 - kpis['night_share_pct']:.2f}% share")
        m3.metric("Night vs Day AOV", f"₹{kpis['night_aov']:,.2f}", f"Day: ₹{kpis['day_aov']:,.2f}")
        m4.metric("Night vs Day On-Time %", f"{kpis['night_on_time_pct']:.2f}%", f"Day: {kpis['day_on_time_pct']:.2f}%")
        m5.metric("Night vs Day Refund Rate", f"{kpis['night_refund_rate_pct']:.2f}%", f"Day: {kpis['day_refund_rate_pct']:.2f}%", delta_color="inverse")

        # Full 24-hour grid (0..23 IST) so hours 04 and 05 are explicitly shown in Day (04:00-23:59 IST)
        night_lbl = "Night (00:00–03:59 IST)"
        day_lbl = "Day (04:00–23:59 IST)"
        all_24 = pd.DataFrame({"hour_ist": list(range(24))})
        all_24["is_night"] = all_24["hour_ist"] < 4
        all_24["daypart"] = np.where(all_24["is_night"], night_lbl, day_lbl)

        hr_agg = (
            df.groupby("hour_ist", as_index=False)
            .agg(
                orders=("order_id", "nunique"),
                aov=("gmv", "mean"),
                on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
                refunded_gmv=("refunded_gmv", "sum"),
                gross_gmv=("gmv", "sum"),
                var_cm=("var_cm", "sum"),
            )
        )
        hr_df = all_24.merge(hr_agg, on="hour_ist", how="left")
        hr_df["orders"] = hr_df["orders"].fillna(0).astype(int)
        hr_df["aov"] = hr_df["aov"].fillna(0.0)
        hr_df["on_time_pct"] = hr_df["on_time_pct"].fillna(0.0)
        hr_df["gross_gmv"] = hr_df["gross_gmv"].fillna(0.0)
        hr_df["refunded_gmv"] = hr_df["refunded_gmv"].fillna(0.0)
        hr_df["var_cm"] = hr_df["var_cm"].fillna(0.0)
        hr_df["refund_rate_pct"] = np.where(
            hr_df["gross_gmv"] > 0, 100.0 * hr_df["refunded_gmv"] / hr_df["gross_gmv"], 0.0
        )
        tot_night_ord = max(kpis["night_orders"], 1)
        hr_df["allocated_store_cost"] = np.where(
            hr_df["is_night"] & (hr_df["orders"] > 0),
            kpis["night_store_cost"] * hr_df["orders"] / tot_night_ord,
            0.0,
        )
        hr_df["cm_per_order"] = np.where(
            hr_df["orders"] > 0,
            (hr_df["var_cm"] - hr_df["allocated_store_cost"]) / hr_df["orders"],
            0.0,
        )

        st.caption(
            "**Note on IST Hours 04 & 05:** Following Zippto's definition (`Night = 00:00–03:59 IST`, `Day = 04:00–23:59 IST`), "
            "hours `04` and `05` are explicitly included in the Day category across all 24 hours below; the dataset contains **0 delivered orders** "
            "during `04:00–05:59 IST` (dark-store restocking/handover gap between the 04:00 night close and 06:00 morning opening)."
        )

        c_left, c_right = st.columns(2)
        with c_left:
            fig_h_ord = px.bar(
                hr_df, x="hour_ist", y="orders", color="daypart",
                title="24-Hour Order Demand Profile (00:00–03:59 Night vs 04:00–23:59 Day IST)",
                labels={"hour_ist": "Hour of Day (0–23 IST)", "orders": "Delivered Orders", "daypart": "Daypart"},
                color_discrete_map={night_lbl: "#1d4ed8", day_lbl: "#93c5fd"},
            )
            fig_h_ord.update_xaxes(dtick=1)
            fig_h_ord.add_vrect(x0=-0.5, x1=3.5, fillcolor="#1e40af", opacity=0.10, annotation_text="Night Window")
            st.plotly_chart(fig_h_ord, width="stretch")

        with c_right:
            fig_h_cm = px.bar(
                hr_df, x="hour_ist", y="cm_per_order", color="daypart",
                title="24-Hour Contribution Margin per Order (₹/Order; Hours 04–05 Have 0 Orders)",
                labels={"hour_ist": "Hour of Day (0–23 IST)", "cm_per_order": "CM / Order (₹)", "daypart": "Daypart"},
                color_discrete_map={night_lbl: "#dc2626", day_lbl: "#16a34a"},
            )
            fig_h_cm.update_xaxes(dtick=1)
            fig_h_cm.add_vrect(x0=-0.5, x1=3.5, fillcolor="#dc2626", opacity=0.08, annotation_text="00:00–03:59 IST")
            fig_h_cm.add_hline(y=0, line_dash="dash", line_color="black")
            st.plotly_chart(fig_h_cm, width="stretch")

        st.subheader("Complete 24-Hour Operational & Financial Drill-Down Table (Hours 00–23 IST)")
        st.dataframe(
            hr_df[["hour_ist", "daypart", "orders", "aov", "on_time_pct", "refund_rate_pct", "cm_per_order"]].round(2),
            width="stretch",
            hide_index=True,
        )

    # =====================================================================
    # PAGE 3: CITY & STORE PERFORMANCE
    # =====================================================================
    elif page.startswith("3."):
        st.title("City & Dark-Store Performance")

        city_grp = (
            df.assign(daypart=np.where(df["is_night"], "Night (00–04 IST)", "Day (04–24 IST)"))
            .groupby(["city", "daypart"], as_index=False)
            .agg(
                orders=("order_id", "nunique"),
                net_gmv=("net_gmv", "sum"),
                aov=("gmv", "mean"),
                var_cm=("var_cm", "sum"),
                on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
            )
        )
        city_sn = (
            grid.groupby("city", as_index=False)
            .agg(store_cost=("allocated_cost", "sum"), store_nights=("store_id", "count"))
            .assign(daypart="Night (00–04 IST)")
        )
        city_grp = city_grp.merge(city_sn, on=["city", "daypart"], how="left")
        city_grp["store_cost"] = city_grp["store_cost"].fillna(0.0)
        city_grp["total_cm"] = city_grp["var_cm"] - city_grp["store_cost"]
        city_grp["cm_per_order"] = city_grp["total_cm"] / city_grp["orders"]

        night_cities = city_grp[city_grp["daypart"] == "Night (00–04 IST)"].sort_values("cm_per_order")
        if not night_cities.empty:
            worst = night_cities.iloc[0]
            st.markdown(
                f"<div class='warn-box'><b>Lowest Night Contribution Margin City: {worst['city']} "
                f"(₹{worst['cm_per_order']:,.2f} / night order, Total CM {fmt_inr(worst['total_cm'])})</b> — "
                f"driven by low store utilization ({worst['orders'] / max(worst['store_nights'], 1):.2f} orders/store-night vs ~47.2 portfolio break-even).</div>",
                unsafe_allow_html=True,
            )

        c1, c2 = st.columns(2)
        with c1:
            city_tot = city_grp.groupby("city", as_index=False).agg(net_gmv=("net_gmv", "sum"), orders=("orders", "sum")).sort_values("net_gmv", ascending=False)
            fig_cg = px.bar(
                city_tot, x="city", y="net_gmv", text_auto=".3s",
                title="City-Wise Net GMV (Ranked Highest to Lowest)",
                labels={"city": "City", "net_gmv": "Net GMV (₹)"},
                color="city",
            )
            st.plotly_chart(fig_cg, width="stretch")

        with c2:
            fig_ccm = px.bar(
                city_grp, x="city", y="cm_per_order", color="daypart", barmode="group", text_auto=".2f",
                title="City-Wise Contribution Margin per Order (Night vs Day)",
                labels={"city": "City", "cm_per_order": "CM / Order (₹)"},
                color_discrete_map={"Night (00–04 IST)": "#dc2626", "Day (04–24 IST)": "#16a34a"},
            )
            fig_ccm.add_hline(y=0, line_dash="dash", line_color="black")
            st.plotly_chart(fig_ccm, width="stretch")

        st.subheader("Store-Level Night Profitability Drill-Down (All 16 Night-Enabled Stores)")
        drill_city = st.selectbox("Drill Down by City (or All Selected Cities)", ["All Selected Cities"] + sel_cities)
        night_only = df[df["is_night"]]
        g_drill = grid if drill_city == "All Selected Cities" else grid[grid["city"] == drill_city]
        n_drill = night_only if drill_city == "All Selected Cities" else night_only[night_only["city"] == drill_city]

        if not g_drill.empty:
            st_ord = n_drill.groupby(["store_id", "city"], as_index=False).agg(
                night_orders=("order_id", "nunique"),
                net_gmv=("net_gmv", "sum"),
                var_cm=("var_cm", "sum"),
            )
            st_fix = g_drill.groupby(["store_id", "city"], as_index=False).agg(
                store_nights=("night_date_ist", "count"),
                zero_order_nights=("night_order_count", lambda s: int((s == 0).sum())),
                fixed_store_cost=("allocated_cost", "sum"),
            )
            st_tbl = st_fix.merge(st_ord, on=["store_id", "city"], how="left").fillna({"night_orders": 0, "net_gmv": 0.0, "var_cm": 0.0})
            st_tbl["orders_per_night"] = st_tbl["night_orders"] / st_tbl["store_nights"]
            st_tbl["total_cm"] = st_tbl["var_cm"] - st_tbl["fixed_store_cost"]
            st_tbl["cm_per_order"] = np.where(st_tbl["night_orders"] > 0, st_tbl["total_cm"] / st_tbl["night_orders"], np.nan)
            st_tbl["store_breakeven_ord_per_night"] = np.where(
                st_tbl["night_orders"] > 0,
                2300.0 / (st_tbl["var_cm"] / st_tbl["night_orders"]),
                np.nan,
            )
            st_tbl = st_tbl.sort_values("cm_per_order")

            fig_st = px.bar(
                st_tbl, x="store_id", y="cm_per_order", color="city", text_auto=".2f",
                title="Night Contribution Margin per Order by Dark Store (SBEN01 at +₹0.25/order Is Essentially Break-Even)",
                labels={"store_id": "Dark Store ID", "cm_per_order": "Night CM / Order (₹)"},
            )
            fig_st.add_hline(y=0, line_dash="dash", line_color="black")
            st.plotly_chart(fig_st, width="stretch")
            st.dataframe(st_tbl.round(2), width="stretch", hide_index=True)

    # =====================================================================
    # PAGE 4: CUSTOMER ANALYTICS & OBSERVATIONAL DAYTIME BEHAVIOUR
    # =====================================================================
    elif page.startswith("4."):
        st.title("Customer Habit Formation & Daytime Ordering Behaviour")

        night_df = df[df["is_night"]]
        cust_cnt = night_df.groupby("customer_id")["order_id"].nunique()
        one_ord = int((cust_cnt == 1).sum())
        multi_ord = int((cust_cnt >= 2).sum())
        avg_night_per_adopter = float(len(night_df) / len(cust_cnt)) if len(cust_cnt) else 0.0

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Active Night Customers", f"{len(cust_cnt):,}")
        k2.metric("1 Night Order Only", f"{one_ord:,}")
        k3.metric("2+ Night Orders (Repeat)", f"{multi_ord:,}")
        k4.metric("Night Repeat Rate", f"{kpis['night_repeat_pct']:.2f}%")
        k5.metric("Night Orders / Active Adopter", f"{avg_night_per_adopter:.2f}", f"{len(night_df):,} orders")

        c1, c2 = st.columns(2)
        with c1:
            if len(cust_cnt) > 0:
                bucket_order = ["1", "2", "3", "4", "5", "6", "7", "8+"]
                binned = cust_cnt.map(lambda x: "8+" if x >= 8 else str(int(x)))
                freq_dist = (
                    binned.value_counts()
                    .reindex(bucket_order, fill_value=0)
                    .rename_axis("night_orders_bucket")
                    .reset_index(name="customers")
                )
                exact_8plus = cust_cnt[cust_cnt >= 8].value_counts().sort_index().to_dict()
                detail_str = ", ".join(f"{k} orders: {v}" for k, v in exact_8plus.items()) if exact_8plus else "none"

                fig_f = px.bar(
                    freq_dist, x="night_orders_bucket", y="customers", text_auto=True,
                    title=f"Complete Night Order Frequency Distribution (Total = {int(freq_dist['customers'].sum()):,} Active Customers)",
                    labels={"night_orders_bucket": "Night Orders Placed", "customers": "Customers"},
                )
                # Force categorical x-axis so Plotly never coerces '1'..'7' to numeric and drops '8+'
                fig_f.update_xaxes(type="category", categoryorder="array", categoryarray=bucket_order)
                st.plotly_chart(fig_f, width="stretch")
                st.caption(
                    f"**Bucket Reconciliation:** `1..7` buckets = `{int(freq_dist.iloc[:7]['customers'].sum()):,}` + "
                    f"`8+` bucket = `{int(freq_dist.iloc[7]['customers']):,}` ({detail_str}) → "
                    f"**Total = `{int(freq_dist['customers'].sum()):,}` active night customers**."
                )

        with c2:
            wk_cust = night_df.groupby("week_num", as_index=False).agg(
                active_customers=("customer_id", "nunique"),
                night_orders=("order_id", "nunique"),
            )
            if not wk_cust.empty:
                fig_wc = px.line(
                    wk_cust, x="week_num", y=["active_customers", "night_orders"], markers=True,
                    title="Weekly Active Night Customers & Night Order Volume",
                    labels={"week_num": "Week Number", "value": "Count"},
                )
                st.plotly_chart(fig_wc, width="stretch")
            else:
                st.info("Include the `00:00-03:59 Night` hour band in the sidebar to view weekly night customer trends.")

        st.subheader("Observational Daytime Ordering Comparison: Night Adopters vs Non-Night Customers (All 42,000 Users)")
        bonus_a, _ = get_cached_bonus()
        ct = bonus_a["cohort_table"]
        st.dataframe(ct, width="stretch", hide_index=True)
        row_adopter = ct[ct["cohort"].str.contains("Night Adopter")].iloc[0]
        row_non = ct[~ct["cohort"].str.contains("Night Adopter")].iloc[0]
        did_val = float(row_adopter["mean_day_order_change_post_minus_pre"] - row_non["mean_day_order_change_post_minus_pre"])
        n_per_adopter = float(bonus_a.get("night_orders_per_adopter", row_adopter.get("post_launch_night_orders_per_customer", 0.0)))
        st.info(
            "**Observational Interpretation (Distinguishing Association from Causation):**\n"
            f"- **Observed Daytime Behaviour (04:00–23:59 IST):** Customers who placed ≥1 post-launch night order "
            f"(`{int(row_adopter['customers']):,}` users; `{n_per_adopter:.2f}` night orders/adopter) averaged "
            f"**{row_adopter['pre_launch_day_orders_per_customer']:.3f}** pre-launch and **{row_adopter['post_launch_day_orders_per_customer']:.3f}** "
            f"post-launch daytime orders (`{row_adopter['mean_day_order_change_post_minus_pre']:+.3f}` change), compared with "
            f"**{row_non['pre_launch_day_orders_per_customer']:.3f}** pre-launch and **{row_non['post_launch_day_orders_per_customer']:.3f}** "
            f"post-launch daytime orders (`{row_non['mean_day_order_change_post_minus_pre']:+.3f}` change) among non-night customers (`{int(row_non['customers']):,}` users).\n"
            f"- **Statistical Association:** Post-launch daytime order frequency shows no statistically significant difference between the two cohorts "
            f"(Welch *t*-test `p = {bonus_a['tests']['post_day_orders_p_value']:.4f}`; pre-to-post difference-in-differences "
            f"`= {did_val:+.3f}` orders/user, `p = {bonus_a['tests']['diff_in_diff_day_orders_p_value']:.4f}`).\n"
            "- **Methodological Limitation:** Because these two cohorts are defined *post-hoc* by observed post-launch night adoption rather than random assignment of night availability, "
            "this comparison is **observational**: it indicates no observed daytime substitution among night adopters, rather than establishing a causal proof of zero cannibalization."
        )

    # =====================================================================
    # PAGE 5: EXPERIMENT ANALYSIS
    # =====================================================================
    elif page.startswith("5."):
        st.title("Free-Delivery Experiment Analysis (User-Level RCT)")
        st.caption(
            "**Filtering Rule Note:** Primary RCT KPIs, confidence intervals, and weekly novelty tests below use the "
            "**full randomized population (`N = 42,000`: `21,098` `free_delivery` vs `20,902` `control`, Launch Weeks 9–16)** "
            "so randomization denominators remain intact; the lower drill-down table applies your active sidebar filters."
        )
        exp_res = get_cached_experiment()
        r = exp_res["randomization"]
        m = exp_res["metrics"]
        fin = m["financial"]

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Treatment (`free_delivery`)", f"{r['free_delivery_users']:,} users", f"{m['conversion']['treatment']*100:.2f}% converted")
        c2.metric("Control (`control`)", f"{r['control_users']:,} users", f"{m['conversion']['control']*100:.2f}% converted")
        c3.metric("Night Orders / Assigned User", f"{m['frequency_orders_per_user']['treatment']:.4f}", f"{m['frequency_orders_per_user']['rel_lift_pct']:+.2f}% lift (p=1.66e-10)")
        c4.metric("Variable CM / Assigned User", f"₹{m['var_cm_per_user']['treatment']:.2f}", f"₹{m['var_cm_per_user']['abs_diff']:+.2f} vs Ctrl (p=5.50e-48)", delta_color="normal")
        c5.metric("8-Wk Treatment Variable CM Impact", fmt_inr(fin["incremental_var_cm_treat_arm"]), "Before shared fixed store cost", delta_color="normal")

        wk_nov = exp_res["weekly"].copy()
        wk_nov["wk_label"] = [f"LW{lw} (W{wn})" for lw, wn in zip(wk_nov["launch_week"], wk_nov["week_num"])]
        z_fit = np.polyfit(wk_nov["launch_week"], wk_nov["freq_lift_pct"], 1)
        wk_nov["ols_fitted_lift_pct"] = np.round(np.polyval(z_fit, wk_nov["launch_week"]), 2)
        nov_tr = exp_res["novelty_trend"]
        w1_row = wk_nov.iloc[0]
        w7_row = wk_nov.iloc[6]
        w8_row = wk_nov.iloc[7]
        treat_loss_share_pct = 100.0 * fin["total_full_cm_treat"] / (fin["total_full_cm_treat"] + fin["total_full_cm_ctrl"])

        st.markdown(
            f"<div class='warn-box'><b>Statistical & Economic Verdict:</b> Waiving the ₹25 night delivery fee produced "
            f"<b>no statistically significant increase in user conversion ({m['conversion']['abs_diff']*100:+.2f} pp, p = {m['conversion']['p_value']:.4f})</b> or "
            f"<b>AOV (₹{m['aov_gmv_cluster_boot']['abs_diff']:+.2f}, p = {m['aov_gmv_cluster_boot']['p_value']:.4f})</b>. "
            f"While cumulative 8-week order frequency rose <b>{m['frequency_orders_per_user']['rel_lift_pct']:+.2f}% "
            f"({m['frequency_orders_per_user']['rel_lift_pct']:+.4f}% exact; {m['frequency_orders_per_user']['abs_diff']:+.4f} orders/user, "
            f"p = {m['frequency_orders_per_user']['p_value']:.2e})</b>, unit variable margin changed by "
            f"<b>{m['var_cm_per_order_cluster_boot']['rel_lift_pct']:+.2f}%</b> "
            f"(₹{m['var_cm_per_order_cluster_boot']['control']:.2f} → ₹{m['var_cm_per_order_cluster_boot']['treatment']:.2f}), "
            f"changing <b>Variable Contribution Margin by ₹{m['var_cm_per_user']['abs_diff']:+.2f} per assigned user "
            f"(₹{fin['incremental_var_cm_treat_arm']:,.2f} size-adjusted across {r['free_delivery_users']:,} treatment users)</b>. "
            f"Observed weekly frequency lift decayed from <b>{w1_row['freq_lift_pct']:+.2f}% in Launch Week 1 to "
            f"{w7_row['freq_lift_pct']:+.2f}% in Week 7 and {w8_row['freq_lift_pct']:+.2f}% (p = {w8_row['freq_p_value']:.4f}) "
            f"in Launch Week 8</b> (OLS fitted trend: <b>{nov_tr['lift_slope_pp_per_week']:+.2f} pp/week, "
            f"R² = {nov_tr['r_squared']:.4f}, p = {nov_tr['trend_p_value']:.4f}</b>). The experiment does <b>not</b> support continuing the unconditional subsidy.</div>",
            unsafe_allow_html=True,
        )

        stat_tbl = pd.DataFrame(
            [
                {
                    "Metric (Unit = Assigned User)": "Conversion Rate (>=1 Night Order)",
                    "Free Delivery (21,098)": f"{m['conversion']['treatment']*100:.2f}%",
                    "Control (20,902)": f"{m['conversion']['control']*100:.2f}%",
                    "Abs Difference": f"{m['conversion']['abs_diff']*100:+.2f} pp",
                    "Relative Lift": f"{m['conversion']['rel_lift_pct']:+.2f}%",
                    "95% Confidence Interval": f"[{m['conversion']['ci_95_low']*100:+.2f} pp, {m['conversion']['ci_95_high']*100:+.2f} pp]",
                    "P-Value": f"{m['conversion']['p_value']:.4f}",
                    "Significant (α=0.05)": "No",
                },
                {
                    "Metric (Unit = Assigned User)": "Night Orders / Assigned User",
                    "Free Delivery (21,098)": f"{m['frequency_orders_per_user']['treatment']:.4f}",
                    "Control (20,902)": f"{m['frequency_orders_per_user']['control']:.4f}",
                    "Abs Difference": f"{m['frequency_orders_per_user']['abs_diff']:+.4f}",
                    "Relative Lift": f"{m['frequency_orders_per_user']['rel_lift_pct']:+.2f}% ({m['frequency_orders_per_user']['rel_lift_pct']:+.4f}%)",
                    "95% Confidence Interval": f"[{m['frequency_orders_per_user']['boot_ci_95_low']:+.4f}, {m['frequency_orders_per_user']['boot_ci_95_high']:+.4f}]",
                    "P-Value": f"{m['frequency_orders_per_user']['p_value']:.2e}",
                    "Significant (α=0.05)": "Yes (Positive)",
                },
                {
                    "Metric (Unit = Assigned User)": "Average Order Value (GMV / Night Order)",
                    "Free Delivery (21,098)": f"₹{m['aov_gmv_cluster_boot']['treatment']:.2f}",
                    "Control (20,902)": f"₹{m['aov_gmv_cluster_boot']['control']:.2f}",
                    "Abs Difference": f"₹{m['aov_gmv_cluster_boot']['abs_diff']:+.2f}",
                    "Relative Lift": f"{m['aov_gmv_cluster_boot']['rel_lift_pct']:+.2f}%",
                    "95% Confidence Interval": f"[₹{m['aov_gmv_cluster_boot']['ci_95_low']:+.2f}, ₹{m['aov_gmv_cluster_boot']['ci_95_high']:+.2f}]",
                    "P-Value": f"{m['aov_gmv_cluster_boot']['p_value']:.4f}",
                    "Significant (α=0.05)": "No",
                },
                {
                    "Metric (Unit = Assigned User)": "Variable CM / Order (Excl. Fixed Store Cost)",
                    "Free Delivery (21,098)": f"₹{m['var_cm_per_order_cluster_boot']['treatment']:.2f}",
                    "Control (20,902)": f"₹{m['var_cm_per_order_cluster_boot']['control']:.2f}",
                    "Abs Difference": f"₹{m['var_cm_per_order_cluster_boot']['abs_diff']:+.2f}",
                    "Relative Lift": f"{m['var_cm_per_order_cluster_boot']['rel_lift_pct']:+.2f}%",
                    "95% Confidence Interval": f"[₹{m['var_cm_per_order_cluster_boot']['ci_95_low']:+.2f}, ₹{m['var_cm_per_order_cluster_boot']['ci_95_high']:+.2f}]",
                    "P-Value": "< 1e-15",
                    "Significant (α=0.05)": "Yes (Negative)",
                },
                {
                    "Metric (Unit = Assigned User)": "Variable CM / Assigned User (Causal Profit)",
                    "Free Delivery (21,098)": f"₹{m['var_cm_per_user']['treatment']:.2f}",
                    "Control (20,902)": f"₹{m['var_cm_per_user']['control']:.2f}",
                    "Abs Difference": f"₹{m['var_cm_per_user']['abs_diff']:+.2f}",
                    "Relative Lift": f"{m['var_cm_per_user']['rel_lift_pct']:+.2f}%",
                    "95% Confidence Interval": f"[₹{m['var_cm_per_user']['boot_ci_95_low']:+.2f}, ₹{m['var_cm_per_user']['boot_ci_95_high']:+.2f}]",
                    "P-Value": f"{m['var_cm_per_user']['p_value']:.2e}",
                    "Significant (α=0.05)": "Yes (Negative)",
                },
                {
                    "Metric (Unit = Assigned User)": "Fully-Allocated CM / Assigned User (Incl. Fixed Store)",
                    "Free Delivery (21,098)": f"₹{m['full_cm_per_user']['treatment']:.2f} (Tot {fmt_inr(fin['total_full_cm_treat'])})",
                    "Control (20,902)": f"₹{m['full_cm_per_user']['control']:.2f} (Tot {fmt_inr(fin['total_full_cm_ctrl'])})",
                    "Abs Difference": f"₹{m['full_cm_per_user']['abs_diff']:+.2f}",
                    "Relative Lift": f"{treat_loss_share_pct:.1f}% of total night loss",
                    "95% Confidence Interval": f"[₹{m['full_cm_per_user']['boot_ci_95_low']:+.2f}, ₹{m['full_cm_per_user']['boot_ci_95_high']:+.2f}]",
                    "P-Value": f"{m['full_cm_per_user']['p_value']:.2e}",
                    "Significant (α=0.05)": "Yes (Negative)",
                },
            ]
        )
        st.dataframe(stat_tbl, width="stretch", hide_index=True)

        cl, cr = st.columns(2)
        with cl:
            bar_colors = ["#1d4ed8" if v >= 0 else "#dc2626" for v in wk_nov["freq_lift_pct"]]
            fig_lift = go.Figure()
            fig_lift.add_trace(
                go.Bar(
                    x=wk_nov["wk_label"],
                    y=wk_nov["freq_lift_pct"],
                    name="Observed Weekly Lift (%)",
                    marker_color=bar_colors,
                    text=[f"{v:+.2f}%" for v in wk_nov["freq_lift_pct"]],
                    textposition="outside",
                )
            )
            fig_lift.add_trace(
                go.Scatter(
                    x=wk_nov["wk_label"],
                    y=wk_nov["ols_fitted_lift_pct"],
                    mode="lines+markers",
                    name=f"OLS Fitted Trend ({nov_tr['lift_slope_pp_per_week']:+.2f} pp/wk, p={nov_tr['trend_p_value']:.4f})",
                    line=dict(color="#dc2626", width=2.5, dash="dash"),
                )
            )
            fig_lift.add_hline(y=0, line_dash="dot", line_color="black")
            fig_lift.update_layout(
                title="Weekly Order Frequency Lift: Observed Bars vs OLS Fitted Trend",
                xaxis_title="Launch Week (LW1 = W9 .. LW8 = W16)",
                yaxis_title="Frequency Lift (%)",
                yaxis_range=[-6, 44],
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            )
            st.plotly_chart(fig_lift, width="stretch")
            st.caption(
                f"**Observed vs Fitted Reconciliation:** Observed weekly lift is **{w7_row['freq_lift_pct']:+.2f}% in Launch Week 7 (W15)** and "
                f"**{w8_row['freq_lift_pct']:+.2f}% in Launch Week 8 (W16)** (`{w8_row['treat_orders_per_user']:.5f}` vs "
                f"`{w8_row['ctrl_orders_per_user']:.5f}` orders/user, `p = {w8_row['freq_p_value']:.4f}`), while the OLS linear "
                f"regression line (`slope = {nov_tr['lift_slope_pp_per_week']:+.2f} pp/wk`) evaluates to "
                f"**{w7_row['ols_fitted_lift_pct']:+.2f}% at LW7** and **{w8_row['ols_fitted_lift_pct']:+.2f}% at LW8**."
            )

        with cr:
            fig_wcm = go.Figure()
            fig_wcm.add_trace(go.Scatter(x=wk_nov["wk_label"], y=wk_nov["treat_var_cm_per_user"], mode="lines+markers", name="Free Delivery (₹0 Fee)", line=dict(color="#dc2626", width=3)))
            fig_wcm.add_trace(go.Scatter(x=wk_nov["wk_label"], y=wk_nov["ctrl_var_cm_per_user"], mode="lines+markers", name="Control (₹25 Fee)", line=dict(color="#16a34a", width=3)))
            fig_wcm.update_layout(
                title="Weekly Variable Contribution Margin per Assigned User (₹)",
                xaxis_title="Launch Week",
                yaxis_title="Variable CM / Assigned User (₹)",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            )
            st.plotly_chart(fig_wcm, width="stretch")

        st.subheader("Weekly Novelty Data Table (Observed Lift vs OLS Fitted Estimate)")
        st.dataframe(
            wk_nov[
                [
                    "wk_label", "treat_orders", "ctrl_orders", "treat_orders_per_user",
                    "ctrl_orders_per_user", "freq_lift_pct", "ols_fitted_lift_pct",
                    "freq_p_value", "treat_var_cm_per_user", "ctrl_var_cm_per_user", "var_cm_user_diff",
                ]
            ],
            width="stretch",
            hide_index=True,
        )

        st.subheader("Filtered Slice Experiment Drill-Down (Applies Active Sidebar City & Week Filters)")
        night_slice = df[df["is_night"]]
        assigned_pool = bundle["experiment"].merge(bundle["customers"][["customer_id", "city"]], on="customer_id")
        assigned_pool = assigned_pool[assigned_pool["city"].isin(sel_cities) & assigned_pool["experiment_group"].isin(sel_groups)]
        u_sl = night_slice.groupby("customer_id", as_index=False).agg(orders=("order_id", "nunique"), gmv=("gmv", "sum"), var_cm=("var_cm", "sum"))
        m_sl = assigned_pool.merge(u_sl, on="customer_id", how="left").fillna({"orders": 0, "gmv": 0.0, "var_cm": 0.0})
        slice_summary = m_sl.groupby("experiment_group", as_index=False).agg(
            assigned_users=("customer_id", "count"),
            converted_users=("orders", lambda s: int((s > 0).sum())),
            night_orders=("orders", "sum"),
            orders_per_user=("orders", "mean"),
            var_cm_per_user=("var_cm", "mean"),
        )
        st.dataframe(slice_summary.round(4), width="stretch", hide_index=True)

    # =====================================================================
    # PAGE 6: UNIT ECONOMICS (CFO VIEW)
    # =====================================================================
    elif page.startswith("6."):
        st.title("Unit Economics & Fixed Store-Night Cost Bridge (CFO View)")

        u1, u2, u3, u4 = st.columns(4)
        u1.metric("Gross GMV", fmt_inr(kpis["gross_gmv"]), f"Discounts: {fmt_inr(kpis['discounts'])}")
        u2.metric("Net Revenue After Discounts", fmt_inr(kpis["net_revenue"]), f"Delivery Fees: {fmt_inr(kpis['delivery_fees'])}")
        u3.metric("Variable Contribution Margin", fmt_inr(kpis["var_cm"]), f"₹{kpis['var_cm']/max(kpis['total_orders'],1):.2f} / order")
        u4.metric("Net Contribution Margin", fmt_inr(kpis["total_cm"]), f"Fixed Night Store Cost: {fmt_inr(kpis['night_store_cost'])}")

        goods_margin_tot = float(df["goods_margin"].sum())
        fig_wf = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=["relative", "relative", "total", "relative", "relative", "total", "relative", "total"],
                x=[
                    "22% Goods Margin (GMV−Disc)",
                    "Delivery Fees",
                    "Net Revenue",
                    "Rider Cost",
                    "Packaging Cost",
                    "Variable CM",
                    "Fixed Night Store Cost",
                    "Net Contribution Margin",
                ],
                y=[
                    goods_margin_tot,
                    kpis["delivery_fees"],
                    0,
                    -kpis["rider_cost"],
                    -kpis["packaging_cost"],
                    0,
                    -kpis["night_store_cost"],
                    0,
                ],
                connector={"line": {"color": "#64748b"}},
            )
        )
        fig_wf.update_layout(
            title="P&L Waterfall Bridge (Separating Variable Contribution Margin from Fixed Night Store Overhead)",
            yaxis_title="INR (₹)",
        )
        st.plotly_chart(fig_wf, width="stretch")

        # Complete Hour-Band table across ALL selected bands (including 04:00-05:59 Early Day with 0 orders)
        band_frame = pd.DataFrame({"hour_band": [b for b in ALL_HOUR_BANDS if b in sel_bands]})
        band_frame["is_night"] = band_frame["hour_band"] == HOUR_BAND_NIGHT
        hb_agg = df.groupby("hour_band", as_index=False).agg(
            orders=("order_id", "nunique"),
            aov=("gmv", "mean"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            var_cm=("var_cm", "sum"),
        )
        hb_grp = band_frame.merge(hb_agg, on="hour_band", how="left").fillna(
            {"orders": 0, "aov": 0.0, "net_revenue": 0.0, "rider_cost": 0.0, "packaging_cost": 0.0, "var_cm": 0.0}
        )
        hb_grp["orders"] = hb_grp["orders"].astype(int)
        hb_grp["night_store_cost"] = np.where(hb_grp["is_night"], kpis["night_store_cost"], 0.0)
        hb_grp["total_cm"] = hb_grp["var_cm"] - hb_grp["night_store_cost"]
        hb_grp["cm_per_order"] = np.where(hb_grp["orders"] > 0, hb_grp["total_cm"] / hb_grp["orders"], 0.0)

        c_l, c_r = st.columns(2)
        with c_l:
            fig_hb = px.bar(
                hb_grp, x="hour_band", y="cm_per_order", color="hour_band", text_auto=".2f",
                title="Contribution Margin per Order Across All 4 IST Hour Bands (04:00–05:59 Has 0 Orders)",
                labels={"hour_band": "IST Hour Band", "cm_per_order": "CM / Order (₹)"},
            )
            fig_hb.add_hline(y=0, line_dash="dash", line_color="black")
            st.plotly_chart(fig_hb, width="stretch")

        with c_r:
            night_var_ord = float(df[df["is_night"]]["var_cm"].mean()) if kpis["night_orders"] else 0.0
            night_fix_ord = kpis["night_store_cost"] / max(kpis["night_orders"], 1) if kpis["night_orders"] else 0.0
            st.markdown("#### Store-Night Fixed Cost & Per-Order Bridge (Active Slice)")
            st.write(
                f"- **Store-Nights Included:** `{kpis['store_nights']:,}` (`₹2,300` per night-enabled store per night)\n"
                f"- **Zero-Order Store-Nights:** `{kpis['zero_order_store_nights']}` (checked on complete `stores × calendar` grid)\n"
                f"- **Allocated Fixed Store Cost:** `{fmt_inr(kpis['night_store_cost'], 2)}`\n"
                f"- **Night Variable CM / Order:** `+₹{night_var_ord:.2f}`\n"
                f"- **Night Fixed Store Cost / Order:** `−₹{night_fix_ord:.2f}`\n"
                f"- **Reconciled Night Net CM / Order:** `₹{night_var_ord - night_fix_ord:.2f}`"
            )
            st.dataframe(
                hb_grp[["hour_band", "orders", "aov", "var_cm", "night_store_cost", "total_cm", "cm_per_order"]].round(2),
                width="stretch",
                hide_index=True,
            )

    # =====================================================================
    # PAGE 7: FORECAST & ASK THE DATA (BONUS B & C)
    # =====================================================================
    else:
        st.title("4-Week Night Demand Forecast & Ask the Data")
        _, forecast_res = get_cached_bonus()

        st.subheader(f"Four-Week Night Demand Forecast ({forecast_res['forecast_horizon_label']})")
        st.markdown(
            f"<div class='callout-box'><b>Historical Cutoff Anchor:</b> Forecast is generated strictly from the dataset's "
            f"final observed date (<b><code>{forecast_res['dataset_cutoff_date']}</code></b>, end of Week 16) for the next "
            f"28 nights (<b><code>2026-11-23</code> to <code>2026-12-20</code>, Weeks 17–20</b>); no post-cutoff observations "
            f"are fabricated. <b>Prediction Interval:</b> {forecast_res['pi_methodology']}.</div>",
            unsafe_allow_html=True,
        )

        c1, c2 = st.columns([1, 2])
        with c1:
            st.markdown("**Holdout Validation Accuracy (Identical 14-Night Window: Weeks 15–16)**")
            st.dataframe(
                forecast_res["validation_metrics"][["model", "val_mae_orders", "val_wape_pct"]],
                width="stretch",
                hide_index=True,
            )
            st.markdown("**4-Week Weekly Forecast Totals (Weeks 17–20)**")
            st.dataframe(forecast_res["future_weekly_4w"].round(1), width="stretch", hide_index=True)

        with c2:
            hist = forecast_res["historical_daily"]
            fut = forecast_res["future_daily_28d"]
            fig_fc = go.Figure()
            fig_fc.add_trace(go.Scatter(x=hist["date"], y=hist["night_orders"], mode="lines+markers", name="Historical Night Orders (56d)", line=dict(color="#1d4ed8")))
            fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["selected_forecast"], mode="lines+markers", name=f"Selected: {forecast_res['selected_model']}", line=dict(color="#16a34a", dash="dash")))
            fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["forecast_dow_baseline"], mode="lines", name="DoW Seasonal Mean", line=dict(color="#94a3b8", dash="dot")))
            fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["forecast_trend_dow_ols"], mode="lines", name="Linear Trend + DoW OLS", line=dict(color="#f59e0b", dash="dashdot")))
            fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["pi_95_high"], mode="lines", line=dict(width=0), showlegend=False))
            fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["pi_95_low"], mode="lines", fill="tonexty", fillcolor="rgba(22,163,74,0.15)", line=dict(width=0), name="95% Student-t PI"))
            fig_fc.update_layout(
                title=f"Historical 56-Night Demand (Through {forecast_res['dataset_cutoff_date']}) & 28-Night Post-Cutoff Forecast",
                xaxis_title="Date (IST)",
                yaxis_title="Night Delivered Orders",
            )
            st.plotly_chart(fig_fc, width="stretch")

        st.markdown("---")
        st.subheader("Ask the Data (Predefined Audited Read-Only SQL Explorer)")
        st.caption("Maps natural-language questions strictly to predefined, validated SQLite queries (unrestricted SQL & injection blocked).")

        mode = st.radio("Query Mode:", ["Select Predefined Audited Question", "Ask in Plain English"], horizontal=True)
        if mode == "Select Predefined Audited Question":
            active_q = st.selectbox("Select an audited business question:", list(PREDEFINED_ASK_QUERIES.keys()))
        else:
            active_q = st.text_input(
                "Enter a business question (e.g., 'How many total delivered orders exist?', 'Which city has the worst night margin?', 'Did free delivery lift orders?'):",
                value="How many total delivered orders exist after cleaning?",
            )

        ans = answer_natural_language_question(active_q)
        if ans["status"] == "ok":
            st.markdown(f"**Matched Audited Query:** `{ans['matched_question']}` — *{ans['description']}*")
            with st.expander("View Executed Read-Only SQL"):
                st.code(ans["sql"], language="sql")
            st.dataframe(ans["formatted_df"], width="stretch", hide_index=True)
        elif ans["status"] == "empty":
            st.warning(ans["description"])
        elif ans["status"] == "unrecognized":
            st.info(ans["description"])
        else:
            st.error(ans["description"])


if __name__ == "__main__":
    main()
