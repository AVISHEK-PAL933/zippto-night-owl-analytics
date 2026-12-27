"""SQLite analytical database builder and query utilities for Zippto Night Owl."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import (
    AUDIT_DATA_DIR,
    DB_PATH,
    LAUNCH_DATE_IST,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
)


def build_database(
    processed_dir: Path = PROCESSED_DATA_DIR,
    audit_dir: Path = AUDIT_DATA_DIR,
    raw_dir: Path = RAW_DATA_DIR,
    db_path: Path = DB_PATH,
) -> dict[str, int]:
    """Load cleaned CSV tables, cost parameters, and audit summary into SQLite."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    row_counts: dict[str, int] = {}

    table_files = {
        "orders_delivered": processed_dir / "orders_delivered_clean.csv",
        "orders_refunds": processed_dir / "orders_refunds_clean.csv",
        "orders_cancelled": processed_dir / "orders_cancelled_clean.csv",
        "customers": processed_dir / "customers_clean.csv",
        "stores": processed_dir / "stores_clean.csv",
        "riders": processed_dir / "riders_clean.csv",
        "experiment_assignment": processed_dir / "experiment_assignment_clean.csv",
        "cost_rider_by_hour": processed_dir / "cost_rider_by_hour_clean.csv",
    }

    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=OFF;")

        for table_name, csv_path in table_files.items():
            df = pd.read_csv(csv_path, low_memory=False)
            # Normalize booleans to integer 0/1 for clean SQLite filtering
            for col in df.select_dtypes(include=["bool"]).columns:
                df[col] = df[col].astype(int)
            df.to_sql(table_name, conn, if_exists="replace", index=False)
            row_counts[table_name] = len(df)

        # Cost parameters table (from cost_sheet.json)
        with open(raw_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
            cost_sheet = json.load(f)
        cost_params_df = pd.DataFrame(
            [
                {
                    "gross_margin_on_goods": float(cost_sheet["gross_margin_on_goods"]),
                    "packaging_cost_per_order": float(cost_sheet["packaging_cost_per_order"]),
                    "night_store_cost_per_store_per_night_inr": float(
                        cost_sheet["night_store_cost_per_store_per_night_inr"]
                    ),
                    "launch_date_ist": LAUNCH_DATE_IST,
                }
            ]
        )
        cost_params_df.to_sql("cost_params", conn, if_exists="replace", index=False)
        row_counts["cost_params"] = len(cost_params_df)

        # Build compact audit summary table + full issue counts for Q10 / Q11
        audit_df = pd.read_csv(audit_dir / "data_quality_audit.csv", low_memory=False)
        audit_summary = (
            audit_df.groupby(["issue_category", "action"], as_index=False)
            .size()
            .rename(columns={"size": "row_count"})
        )
        audit_summary.to_sql("audit_summary", conn, if_exists="replace", index=False)
        row_counts["audit_summary"] = len(audit_summary)

        # Build complete post-launch operating night dates calendar (every date from launch to max order date)
        min_max = conn.execute(
            "SELECT MIN(order_date_ist), MAX(order_date_ist) FROM orders_delivered WHERE since_launch = 1"
        ).fetchone()
        launch_date = pd.Timestamp(LAUNCH_DATE_IST[:10])
        max_date = pd.Timestamp(min_max[1])
        all_dates = pd.date_range(launch_date, max_date, freq="D").strftime("%Y-%m-%d").tolist()
        night_dates_df = pd.DataFrame({"night_date_ist": all_dates})
        night_dates_df.to_sql("night_calendar", conn, if_exists="replace", index=False)
        row_counts["night_calendar"] = len(night_dates_df)

        # Store-night grid (ALL night-enabled stores x ALL post-launch nights, incl. 0-order nights!)
        conn.execute("DROP TABLE IF EXISTS store_night_grid;")
        conn.execute(
            """
            CREATE TABLE store_night_grid AS
            SELECT
                s.store_id,
                s.city,
                c.night_date_ist,
                p.night_store_cost_per_store_per_night_inr AS store_night_cost,
                COALESCE(o.order_count, 0) AS night_order_count
            FROM stores s
            CROSS JOIN night_calendar c
            CROSS JOIN cost_params p
            LEFT JOIN (
                SELECT
                    store_id,
                    order_date_ist AS night_date_ist,
                    COUNT(DISTINCT order_id) AS order_count
                FROM orders_delivered
                WHERE since_launch = 1 AND is_night = 1
                GROUP BY store_id, order_date_ist
            ) o
                ON s.store_id = o.store_id
               AND c.night_date_ist = o.night_date_ist
            WHERE s.night_enabled = 1
            """
        )
        row_counts["store_night_grid"] = conn.execute("SELECT COUNT(*) FROM store_night_grid").fetchone()[0]

        # Indexes for fast analytical queries
        indexes = [
            "CREATE UNIQUE INDEX idx_deliv_order_id ON orders_delivered(order_id);",
            "CREATE INDEX idx_deliv_launch_night ON orders_delivered(since_launch, is_night);",
            "CREATE INDEX idx_deliv_city ON orders_delivered(city);",
            "CREATE INDEX idx_deliv_cust ON orders_delivered(customer_id);",
            "CREATE INDEX idx_deliv_store_date ON orders_delivered(store_id, order_date_ist);",
            "CREATE INDEX idx_refunds_orig ON orders_refunds(orig_order_id);",
            "CREATE UNIQUE INDEX idx_exp_cust ON experiment_assignment(customer_id);",
            "CREATE UNIQUE INDEX idx_cust_id ON customers(customer_id);",
            "CREATE UNIQUE INDEX idx_store_id ON stores(store_id);",
            "CREATE UNIQUE INDEX idx_rider_id ON riders(rider_id);",
            "CREATE UNIQUE INDEX idx_rider_cost_hr ON cost_rider_by_hour(hour);",
        ]
        for ddl in indexes:
            conn.execute(ddl)
        conn.commit()

    return row_counts


def query_df(sql: str, db_path: Path = DB_PATH, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    """Execute a SQL SELECT query against the analytical SQLite database."""
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=params)


if __name__ == "__main__":
    counts = build_database()
    print("SQLite database built successfully at:", DB_PATH)
    for tbl, n in counts.items():
        print(f"  {tbl:24s}: {n:>8,} rows")
