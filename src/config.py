"""Shared paths and constants for the Week 3 star-schema assignment.

Student: Ömər Əfəndi · ID: M2026201145 · group M656a.
Personal data is produced by ``python gen_w3.py 2026201145``:
domain ``kinoteatr`` with branches Xətai, Nəsimi, Nərimanov.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
DB_DIR = ROOT / "data" / "db"
OUTPUT_DIR = ROOT / "results"
SCREENSHOT_DIR = ROOT / "screenshots"
QUERY_DIR = ROOT / "queries"

STUDENT_NAME = "Ömər Əfəndi"
STUDENT_ID = "M2026201145"
GENERATOR_ID = "2026201145"
GROUP = "M656a"
DOMAIN = "kinoteatr"

# gen_w3.py accepts an integer, so the numeric part of the student ID is used.
GENERATOR_SID = int(GENERATOR_ID)

# Domain vocabulary (kinoteatr): reader/ticket buyer, film, ticket purchase.
PERSON_LABEL = "tamaşaçı"
ITEM_LABEL = "film"
EVENT_LABEL = "bilet satışı"

# SCD Type 2 interval convention: [valid_from, valid_to).
SENTINEL_DATE = "9999-12-31"
INITIAL_VALID_FROM = "2026-01-01"

CSV_KINDS = ("people", "items", "events", "changes")


def raw_csv(kind: str) -> Path:
    """Return the path of one generated raw CSV file."""
    if kind not in CSV_KINDS:
        raise ValueError(f"unknown raw file kind: {kind}")
    return RAW_DIR / f"{DOMAIN}_{kind}_{GENERATOR_ID}.csv"


PEOPLE_CSV = raw_csv("people")
ITEMS_CSV = raw_csv("items")
EVENTS_CSV = raw_csv("events")
CHANGES_CSV = raw_csv("changes")

DB_PATH = DB_DIR / f"w3_{GENERATOR_ID}.duckdb"
SCHEMA_SQL = ROOT / "schema.sql"

TABLE_NAMES = ("dim_date", "dim_branch", "dim_item", "dim_person", "fact_event")

# Results-only comparison query (not a deliverable query of section 5): excluded
# when explaining the slowest deliverable query in 5(f).
QUERY_ALTERNATIVES = {"q5b_rank_alternative"}


def ensure_dirs() -> None:
    for path in (RAW_DIR, DB_DIR, OUTPUT_DIR, SCREENSHOT_DIR, QUERY_DIR):
        path.mkdir(parents=True, exist_ok=True)
