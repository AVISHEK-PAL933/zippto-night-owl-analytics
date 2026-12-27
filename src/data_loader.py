"""Read-only raw data loading utilities for Zippto Night Owl."""

import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import RAW_DATA_DIR


def load_raw_orders(raw_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    """Load raw orders.csv without modifying values or dropping duplicates."""
    return pd.read_csv(raw_dir / "orders.csv", low_memory=False)


def load_customers(raw_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    """Load customers.csv dimension table."""
    return pd.read_csv(raw_dir / "customers.csv")


def load_stores(raw_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    """Load stores.csv dimension table."""
    return pd.read_csv(raw_dir / "stores.csv")


def load_riders(raw_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    """Load riders.csv dimension table."""
    return pd.read_csv(raw_dir / "riders.csv")


def load_experiment_assignment(raw_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    """Load experiment_assignment.csv table."""
    return pd.read_csv(raw_dir / "experiment_assignment.csv")


def load_cost_rider_by_hour(raw_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    """Load hourly rider cost table."""
    return pd.read_csv(raw_dir / "cost_rider_by_hour.csv")


def load_cost_sheet(raw_dir: Path = RAW_DATA_DIR) -> dict[str, Any]:
    """Load cost_sheet.json parameters."""
    with open(raw_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
        return json.load(f)


def load_all_raw(raw_dir: Path = RAW_DATA_DIR) -> dict[str, Any]:
    """Load all raw dataset files into a dictionary."""
    return {
        "orders": load_raw_orders(raw_dir),
        "customers": load_customers(raw_dir),
        "stores": load_stores(raw_dir),
        "riders": load_riders(raw_dir),
        "experiment_assignment": load_experiment_assignment(raw_dir),
        "cost_rider_by_hour": load_cost_rider_by_hour(raw_dir),
        "cost_sheet": load_cost_sheet(raw_dir),
    }
