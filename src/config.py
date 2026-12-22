"""Central configuration, theme palettes, and financial constants for Zippto Night Owl."""

from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_EXTRACTED_DIR = DATA_DIR / "raw" / "extracted"
PROCESSED_DIR = DATA_DIR / "processed"
METADATA_DIR = DATA_DIR / "metadata"
SQL_DIR = PROJECT_ROOT / "sql"
REPORTS_DIR = PROJECT_ROOT / "reports"
ASSETS_DIR = PROJECT_ROOT / "assets"

DUCKDB_PATH = PROCESSED_DIR / "zippto.duckdb"
DELIVERED_PARQUET = PROCESSED_DIR / "orders_delivered.parquet"
STORE_NIGHTS_PARQUET = PROCESSED_DIR / "store_nights.parquet"
EXPERIMENT_PARQUET = PROCESSED_DIR / "experiment_users.parquet"
STORES_PARQUET = PROCESSED_DIR / "stores.parquet"
ANALYTICS_JSON = PROCESSED_DIR / "analytics_bundle.json"
RUN_METADATA_JSON = METADATA_DIR / "run_metadata.json"

DATASET_VERSION = "v1.1"
CLEANING_VERSION = "1.1.0"
LAUNCH_TS_STR = "2026-09-28 00:00:00"
LAUNCH_DATE_STR = "2026-09-28"
NIGHT_HOURS = (0, 1, 2, 3)

LIGHT_THEME = {
    "name": "light",
    "color_scheme": "light",
    "bg": "#F4F6F9",
    "sidebar_bg": "#FFFFFF",
    "surface": "#FFFFFF",
    "surface_alt": "#EEF2F6",
    "input_bg": "#FFFFFF",
    "popover_bg": "#FFFFFF",
    "option_hover_bg": "#EFF6FF",
    "option_hover_text": "#1D4ED8",
    "tag_bg": "#E0E7FF",
    "tag_text": "#1E3A8A",
    "hover_bg": "#F1F5F9",
    "border": "#CBD5E1",
    "border_subtle": "#E2E8F0",
    "text": "#0F172A",
    "text_secondary": "#334155",
    "text_muted": "#475569",
    "accent": "#2563EB",
    "accent_text": "#FFFFFF",
    "night": "#4F46E5",
    "day": "#0284C7",
    "positive": "#047857",
    "positive_bg": "#D1FAE5",
    "negative": "#B91C1C",
    "negative_bg": "#FEE2E2",
    "warning": "#B45309",
    "warning_bg": "#FEF3C7",
    "plotly_template": "plotly_white",
    "plot_bg": "#FFFFFF",
    "grid_color": "rgba(15, 23, 42, 0.08)",
}

DARK_THEME = {
    "name": "dark",
    "color_scheme": "dark",
    "bg": "#090D16",
    "sidebar_bg": "#0F1623",
    "surface": "#131C2E",
    "surface_alt": "#1A253B",
    "input_bg": "#1A253B",
    "popover_bg": "#182236",
    "option_hover_bg": "#2563EB",
    "option_hover_text": "#FFFFFF",
    "tag_bg": "#2563EB",
    "tag_text": "#FFFFFF",
    "hover_bg": "#22304A",
    "border": "#334155",
    "border_subtle": "#22304A",
    "text": "#F8FAFC",
    "text_secondary": "#E2E8F0",
    "text_muted": "#CBD5E1",
    "accent": "#60A5FA",
    "accent_text": "#090D16",
    "night": "#A5B4FC",
    "day": "#38BDF8",
    "positive": "#34D399",
    "positive_bg": "rgba(52, 211, 153, 0.16)",
    "negative": "#F87171",
    "negative_bg": "rgba(248, 113, 113, 0.16)",
    "warning": "#FBBF24",
    "warning_bg": "rgba(251, 191, 36, 0.16)",
    "plotly_template": "plotly_dark",
    "plot_bg": "#131C2E",
    "grid_color": "rgba(226, 232, 240, 0.12)",
}

COLORS = LIGHT_THEME

CITY_STANDARD_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def get_theme(mode: str = "light") -> dict[str, str]:
    """Return active color palette dictionary."""
    return DARK_THEME if mode == "dark" else LIGHT_THEME


def load_cost_sheet() -> dict:
    """Load cost assumptions from raw cost_sheet.json or return verified defaults."""
    cost_path = RAW_EXTRACTED_DIR / "cost_sheet.json"
    if cost_path.exists():
        with open(cost_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "gross_margin_on_goods": 0.22,
        "packaging_cost_per_order": 7.0,
        "night_store_cost_per_store_per_night_inr": 2300.0,
        "notes": "Net revenue = 22% of (GMV - discount) + delivery fee.",
    }
