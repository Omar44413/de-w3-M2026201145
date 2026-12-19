"""Step 3c — load fact_event set-based with a point-in-time join to dim_person.

The events CSV is read directly by DuckDB (``read_csv_auto(:path)``), the
dimension keys are resolved in SQL:
  * dim_person version valid on ``event_date``: valid_from <= event_date < valid_to;
  * dim_item by natural key item_id; dim_branch by branch_name;
  * revenue = quantity × dim_item.price (validated by the table CHECK).

Then a small benchmark compares the set-based load with ``executemany`` on
2 000 rows into a temporary table without constraints (same columns).
"""

from __future__ import annotations

import json
import time

import pandas as pd
from sqlalchemy import Engine, text

from config import EVENTS_CSV, ITEMS_CSV
from db import fetch_df, fetch_scalar, get_engine, table_counts
from outputs import write_json

INSERT_FACTS_SET_BASED = text(
    """
    INSERT INTO fact_event (
        event_id, date_key, person_key, item_key, branch_key,
        quantity, unit_price, revenue
    )
    SELECT CAST(e.event_id AS INTEGER) AS event_id,
           CAST(strftime(CAST(e.event_date AS DATE), '%Y%m%d') AS INTEGER) AS date_key,
           p.person_key,
           i.item_key,
           b.branch_key,
           CAST(e.quantity AS SMALLINT) AS quantity,
           CAST(i.price AS DECIMAL(10, 2)) AS unit_price,
           CAST(CAST(e.quantity AS INTEGER) * i.price AS DECIMAL(12, 2)) AS revenue
    FROM read_csv_auto(:path, header = true) AS e
    JOIN dim_person AS p
      ON p.person_id = CAST(e.person_id AS INTEGER)
     AND CAST(e.event_date AS DATE) >= p.valid_from
     AND CAST(e.event_date AS DATE) <  p.valid_to
    JOIN dim_item AS i
      ON i.item_id = CAST(e.item_id AS INTEGER)
    JOIN dim_branch AS b
      ON b.branch_name = e.branch
    """
)

BENCH_DDL = text(
    """
    CREATE OR REPLACE TEMP TABLE fact_bench (
        event_id INTEGER, date_key INTEGER, person_key INTEGER, item_key INTEGER,
        branch_key INTEGER, quantity SMALLINT, unit_price DECIMAL(10, 2), revenue DECIMAL(12, 2)
    )
    """
)

BENCH_SET_BASED = text(
    """
    INSERT INTO fact_bench (
        event_id, date_key, person_key, item_key, branch_key, quantity, unit_price, revenue
    )
    SELECT CAST(e.event_id AS INTEGER),
           CAST(strftime(CAST(e.event_date AS DATE), '%Y%m%d') AS INTEGER),
           p.person_key, i.item_key, b.branch_key,
           CAST(e.quantity AS SMALLINT),
           CAST(i.price AS DECIMAL(10, 2)),
           CAST(CAST(e.quantity AS INTEGER) * i.price AS DECIMAL(12, 2))
    FROM read_csv_auto(:path, header = true) AS e
    JOIN dim_person AS p
      ON p.person_id = CAST(e.person_id AS INTEGER)
     AND CAST(e.event_date AS DATE) >= p.valid_from
     AND CAST(e.event_date AS DATE) <  p.valid_to
    JOIN dim_item AS i ON i.item_id = CAST(e.item_id AS INTEGER)
    JOIN dim_branch AS b ON b.branch_name = e.branch
    WHERE CAST(e.event_id AS INTEGER) <= :limit_rows
    """
)

BENCH_EXECUTEMANY = text(
    """
    INSERT INTO fact_bench (
        event_id, date_key, person_key, item_key, branch_key, quantity, unit_price, revenue
    )
    VALUES (:event_id, :date_key, :person_key, :item_key, :branch_key, :quantity, :unit_price, :revenue)
    """
)


def load_facts(engine: Engine) -> float:
    t = time.perf_counter()
    with engine.begin() as conn:
        conn.execute(INSERT_FACTS_SET_BASED, {"path": str(EVENTS_CSV)})
    return round(time.perf_counter() - t, 4)


def benchmark(engine: Engine, limit_rows: int = 2000) -> dict:
    with engine.begin() as conn:
        conn.execute(BENCH_DDL)
    # --- set-based on the first 2 000 rows --------------------------------
    t = time.perf_counter()
    with engine.begin() as conn:
        conn.execute(BENCH_SET_BASED, {"path": str(EVENTS_CSV), "limit_rows": limit_rows})
    set_seconds = round(time.perf_counter() - t, 4)

    # --- executemany with the exact same 2 000 rows -----------------------
    rows_df = fetch_df(
        engine,
        f"SELECT event_id, date_key, person_key, item_key, branch_key, quantity, unit_price, revenue "
        f"FROM fact_bench ORDER BY event_id",
    )
    payload = [
        {
            "event_id": int(r.event_id),
            "date_key": int(r.date_key),
            "person_key": int(r.person_key),
            "item_key": int(r.item_key),
            "branch_key": int(r.branch_key),
            "quantity": int(r.quantity),
            "unit_price": float(r.unit_price),
            "revenue": float(r.revenue),
        }
        for r in rows_df.itertuples(index=False)
    ]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM fact_bench"))
    t = time.perf_counter()
    with engine.begin() as conn:
        conn.execute(BENCH_EXECUTEMANY, payload)
    executemany_seconds = round(time.perf_counter() - t, 4)
    bench_rows = int(fetch_scalar(engine, "SELECT COUNT(*) FROM fact_bench"))
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE fact_bench"))
    return {
        "rows": limit_rows,
        "bench_rows_loaded": bench_rows,
        "set_based_seconds": set_seconds,
        "executemany_seconds": executemany_seconds,
        "speedup": round(executemany_seconds / set_seconds, 2) if set_seconds > 0 else None,
    }


def main() -> dict:
    t0 = time.perf_counter()
    engine = get_engine()
    try:
        before = table_counts(engine)
        if before["fact_event"] != 0:
            raise RuntimeError("fact_event is not empty; rerun load_dims.py and scd2.py first")

        load_seconds = load_facts(engine)
        counts = table_counts(engine)

        # --- source-of-truth totals computed independently in pandas -------
        events = pd.read_csv(EVENTS_CSV, encoding="utf-8")
        items = pd.read_csv(ITEMS_CSV, encoding="utf-8")
        expected = events.merge(items[["item_id", "price"]], on="item_id", how="left", validate="many_to_one")
        expected_revenue = round(float((expected["price"] * expected["quantity"]).sum()), 2)
        expected_tickets = int(expected["quantity"].sum())
        expected_events = int(len(events))

        actual = fetch_df(
            engine,
            """
            SELECT COUNT(*) AS events,
                   COUNT(DISTINCT event_id) AS distinct_event_ids,
                   SUM(quantity) AS tickets,
                   ROUND(SUM(revenue), 2) AS revenue,
                   MIN(date_key) AS min_date_key,
                   MAX(date_key) AS max_date_key,
                   COUNT(DISTINCT person_key) AS distinct_person_versions,
                   COUNT(DISTINCT item_key) AS distinct_items,
                   COUNT(DISTINCT branch_key) AS distinct_branches
            FROM fact_event
            """,
        ).iloc[0].to_dict()

        # every fact must match the person version valid on its event date
        point_in_time_ok = int(
            fetch_scalar(
                engine,
                """
                SELECT COUNT(*)
                FROM fact_event AS f
                JOIN dim_person AS p ON p.person_key = f.person_key
                JOIN dim_date AS d ON d.date_key = f.date_key
                WHERE NOT (d.full_date >= p.valid_from AND d.full_date < p.valid_to)
                """,
            )
        )
        # no-invoice check: branch, price, revenue agree with dimensions
        join_mismatch = int(
            fetch_scalar(
                engine,
                """
                SELECT COUNT(*)
                FROM fact_event AS f
                JOIN dim_item AS i ON i.item_key = f.item_key
                WHERE f.unit_price <> i.price OR f.revenue <> f.quantity * i.price
                """,
            )
        )
        # every event lands in exactly one person version
        versions_per_event = fetch_df(
            engine,
            """
            SELECT n_versions, COUNT(*) AS events
            FROM (
                SELECT f.event_id, COUNT(p2.person_key) AS n_versions
                FROM fact_event AS f
                JOIN dim_person AS p1 ON p1.person_key = f.person_key
                JOIN dim_date AS d ON d.date_key = f.date_key
                LEFT JOIN dim_person AS p2
                  ON p2.person_id = p1.person_id
                 AND d.full_date >= p2.valid_from
                 AND d.full_date <  p2.valid_to
                GROUP BY f.event_id
            )
            GROUP BY n_versions
            """,
        )

        # how many facts fall into a later (changed) version vs initial one
        version_breakdown = fetch_df(
            engine,
            """
            SELECT p.is_current,
                   CASE WHEN p.valid_from = DATE '2026-01-01' THEN 'initial' ELSE 'changed' END AS version_kind,
                   COUNT(*) AS events,
                   ROUND(SUM(f.revenue), 2) AS revenue
            FROM fact_event AS f
            JOIN dim_person AS p ON p.person_key = f.person_key
            GROUP BY 1, 2
            ORDER BY 1, 2
            """,
        )

        bench = benchmark(engine, limit_rows=2000)
        total_seconds = round(time.perf_counter() - t0, 4)

        checks = {
            "rows_25000": counts["fact_event"] == expected_events == 25000,
            "revenue_matches_pandas": abs(float(actual["revenue"]) - expected_revenue) < 0.01,
            "tickets_match_pandas": int(actual["tickets"]) == expected_tickets,
            "distinct_event_ids": int(actual["distinct_event_ids"]) == expected_events,
            "point_in_time_versions_ok": point_in_time_ok == 0,
            "price_and_revenue_join_ok": join_mismatch == 0,
            "each_event_one_version": list(versions_per_event["n_versions"].astype(int)) == [1],
        }
        stats = {
            "student_id": "M2026201145",
            "counts": counts,
            "actual": {k: (float(v) if isinstance(v, (float,)) else int(v) if hasattr(v, "item") else v) for k, v in actual.items()},
            "expected": {
                "events": expected_events,
                "tickets": expected_tickets,
                "revenue": expected_revenue,
            },
            "point_in_time_violations": point_in_time_ok,
            "join_mismatches": join_mismatch,
            "versions_per_event": versions_per_event.to_dict(orient="records"),
            "version_breakdown": version_breakdown.to_dict(orient="records"),
            "benchmark": bench,
            "checks": checks,
            "load_seconds": load_seconds,
            "total_seconds": total_seconds,
        }
        write_json("fact_load", stats)
    finally:
        engine.dispose()

    print("=== 3c. fact_event yüklənməsi (set-based, point-in-time join) ===")
    print("Cədvəl sətir sayları: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    print(f"Set-based INSERT: {load_seconds} s (25 000 sətir, read_csv_auto + JOIN)")
    print(f"Hədis sayı: {int(actual['events'])} (gözlənilən {expected_events}), bilet: {int(actual['tickets'])} (gözlənilən {expected_tickets})")
    print(f"Ümumi gəlir: {actual['revenue']} AZN (pandas ilə {expected_revenue} AZN)")
    print(f"date_key aralığı: {actual['min_date_key']} .. {actual['max_date_key']}")
    print(f"Point-in-time pozulmaları: {point_in_time_ok}, qiymət/gəlir uyğunsuzluğu: {join_mismatch}")
    print("Hər hadisə üçün uyğun versiya sayı: " + str(versions_per_event.to_dict(orient="records")))
    print("Versiya növünə görə satış:")
    print(version_breakdown.to_string(index=False))
    print(
        "Benchmark (2000 sətir): set-based={set_based_seconds} s, executemany={executemany_seconds} s, "
        "speedup={speedup}x".format(**bench)
    )
    print("Yoxlamalar: " + json.dumps(checks, ensure_ascii=False))
    if not all(checks.values()):
        raise SystemExit(f"fact load checks failed: {checks}")
    return stats


if __name__ == "__main__":
    main()
