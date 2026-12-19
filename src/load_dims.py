"""Step 3a — create the DuckDB star schema and load the four dimensions.

All INSERT statements are parameterised SQLAlchemy ``text()`` statements.
``dim_date`` is filled by a single ``INSERT ... SELECT`` over DuckDB's
``range()`` for the date range found in the events CSV (2026-01-01..2026-11-28).
"""

from __future__ import annotations

import json
import time

import pandas as pd
from sqlalchemy import Engine, text

from config import (
    CHANGES_CSV,
    EVENTS_CSV,
    INITIAL_VALID_FROM,
    ITEMS_CSV,
    OUTPUT_DIR,
    PEOPLE_CSV,
    SENTINEL_DATE,
)
from db import create_schema, get_engine, reset_database, table_counts

INSERT_BRANCH = text("INSERT INTO dim_branch (branch_name) VALUES (:branch_name)")

INSERT_DATE_RANGE = text(
    """
    INSERT INTO dim_date (
        date_key, full_date, year, quarter, month, month_name,
        day, day_of_week, is_weekend
    )
    SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER) AS date_key,
           CAST(d AS DATE) AS full_date,
           CAST(EXTRACT(year FROM d) AS SMALLINT) AS year,
           CAST(EXTRACT(quarter FROM d) AS SMALLINT) AS quarter,
           CAST(EXTRACT(month FROM d) AS SMALLINT) AS month,
           strftime(d, '%B') AS month_name,
           CAST(EXTRACT(day FROM d) AS SMALLINT) AS day,
           CAST(EXTRACT(isodow FROM d) AS SMALLINT) AS day_of_week,
           (EXTRACT(isodow FROM d) IN (6, 7)) AS is_weekend
    FROM range(
        CAST(:start_date AS DATE),
        CAST(:end_date AS DATE) + INTERVAL 1 DAY,
        INTERVAL 1 DAY
    ) AS t(d)
    """
)

INSERT_ITEM = text(
    """
    INSERT INTO dim_item (item_id, title, category, price)
    VALUES (:item_id, :title, :category, :price)
    """
)

INSERT_PERSON_INITIAL = text(
    """
    INSERT INTO dim_person (
        person_id, name, branch_key, plan, valid_from, valid_to, is_current
    )
    SELECT CAST(:person_id AS INTEGER),
           :name,
           b.branch_key,
           :plan,
           CAST(:valid_from AS DATE),
           CAST(:valid_to AS DATE),
           TRUE
    FROM dim_branch AS b
    WHERE b.branch_name = :branch_name
    """
)


def read_dim_sources() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    people = pd.read_csv(PEOPLE_CSV, encoding="utf-8")
    items = pd.read_csv(ITEMS_CSV, encoding="utf-8")
    events_meta = pd.read_csv(EVENTS_CSV, usecols=["branch", "event_date"], encoding="utf-8")
    changes = pd.read_csv(CHANGES_CSV, usecols=["new_branch"], encoding="utf-8")
    return people, items, events_meta, changes, people


def insert_branches(engine: Engine, branches: list[str]) -> None:
    rows = [{"branch_name": branch} for branch in branches]
    with engine.begin() as conn:
        conn.execute(INSERT_BRANCH, rows)


def insert_dim_date(engine: Engine, start_date: str, end_date: str) -> None:
    with engine.begin() as conn:
        conn.execute(INSERT_DATE_RANGE, {"start_date": start_date, "end_date": end_date})


def insert_items(engine: Engine, items: pd.DataFrame) -> None:
    rows = [
        {
            "item_id": int(row.item_id),
            "title": str(row.title),
            "category": str(row.category),
            "price": round(float(row.price), 2),
        }
        for row in items.itertuples(index=False)
    ]
    with engine.begin() as conn:
        conn.execute(INSERT_ITEM, rows)


def insert_people_initial(engine: Engine, people: pd.DataFrame) -> None:
    rows = [
        {
            "person_id": int(row.person_id),
            "name": str(row.name),
            "branch_name": str(row.branch),
            "plan": str(row.plan),
            "valid_from": INITIAL_VALID_FROM,
            "valid_to": SENTINEL_DATE,
        }
        for row in people.itertuples(index=False)
    ]
    with engine.begin() as conn:
        conn.execute(INSERT_PERSON_INITIAL, rows)


def main() -> dict:
    t0 = time.perf_counter()
    people, items, events_meta, changes, _ = read_dim_sources()

    branches = sorted(
        set(people["branch"].astype(str))
        | set(events_meta["branch"].astype(str))
        | set(changes["new_branch"].astype(str))
    )
    dates = pd.to_datetime(events_meta["event_date"], format="%Y-%m-%d")
    start_date = str(dates.min().date())
    end_date = str(dates.max().date())

    reset_database()
    engine = get_engine()
    stats: dict[str, object] = {}
    try:
        t_schema = time.perf_counter()
        statements = create_schema(engine)
        stats["schema_statements"] = statements
        stats["schema_seconds"] = round(time.perf_counter() - t_schema, 4)

        steps: dict[str, float] = {}

        t = time.perf_counter()
        insert_branches(engine, branches)
        steps["dim_branch"] = round(time.perf_counter() - t, 4)

        t = time.perf_counter()
        insert_dim_date(engine, start_date, end_date)
        steps["dim_date"] = round(time.perf_counter() - t, 4)

        t = time.perf_counter()
        insert_items(engine, items)
        steps["dim_item"] = round(time.perf_counter() - t, 4)

        t = time.perf_counter()
        insert_people_initial(engine, people)
        steps["dim_person_initial"] = round(time.perf_counter() - t, 4)

        counts = table_counts(engine)
        expected = {
            "dim_date": int((dates.max() - dates.min()).days) + 1,
            "dim_branch": len(branches),
            "dim_item": len(items),
            "dim_person": len(people),
            "fact_event": 0,
        }
        if counts != expected:
            raise AssertionError(f"dimension counts mismatch: {counts} != {expected}")

        stats.update(
            {
                "student_id": "M2026201145",
                "database": str(engine.url.database),
                "date_range": [start_date, end_date],
                "branches": branches,
                "counts": counts,
                "insert_seconds": steps,
                "total_seconds": round(time.perf_counter() - t0, 4),
            }
        )
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / "load_dims.json").write_text(
            json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    finally:
        engine.dispose()

    print("=== 3a. Sxem və ölçülərin yüklənməsi (DuckDB + SQLAlchemy) ===")
    print(f"Sxem yaradıldı: {stats['schema_statements']} DDL əmri, {stats['schema_seconds']} s")
    print(f"dim_date aralığı: {start_date} .. {end_date}  ({stats['counts']['dim_date']} gün, range() ilə)")
    print(f"Filiallar: {', '.join(branches)}")
    print("Cədvəl sətir sayıları:")
    for table, count in stats["counts"].items():
        print(f"  {table:12s} {count:6d}")
    print("INSERT müddətləri (s): " + json.dumps(stats["insert_seconds"], ensure_ascii=False))
    return stats


if __name__ == "__main__":
    main()
