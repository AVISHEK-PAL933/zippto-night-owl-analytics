"""Project configuration and fixed business parameters for Zippto Night Owl analytics."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw" / "extracted"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
AUDIT_DATA_DIR = DATA_DIR / "audit"
REPORTS_DIR = PROJECT_ROOT / "reports"
SQL_DIR = PROJECT_ROOT / "sql"
DB_PATH = PROCESSED_DATA_DIR / "zippto_night_owl.db"

# Fixed business definitions (from questions.md)
TIMEZONE_IST = "Asia/Kolkata"
NIGHT_START_HOUR = 0  # inclusive (00:00 IST)
NIGHT_END_HOUR = 4    # exclusive (up to 03:59:59 IST)
LAUNCH_DATE_IST = "2026-09-28 00:00:00"
DATASET_START_DATE_IST = "2026-08-03"
WEEKS_TOTAL = 16
WEEKS_PRE_LAUNCH = 8
WEEKS_POST_LAUNCH = 8

# Canonical city mapping (verified from raw orders.csv unique values)
CITY_CANONICAL_MAP = {
    "Bengaluru": "Bengaluru",
    "bengaluru ": "Bengaluru",
    "Bangalore": "Bengaluru",
    "BLR": "Bengaluru",
    "Mumbai": "Mumbai",
    "mumbai": "Mumbai",
    "Bombay": "Mumbai",
    "Gurugram": "Gurugram",
    "gurugram": "Gurugram",
    "Gurgaon": "Gurugram",
    "Hyderabad": "Hyderabad",
    "hyderabad ": "Hyderabad",
    "Hyd": "Hyderabad",
}

CANONICAL_CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
TEST_CUSTOMER_ID = "C_TEST_QA"
