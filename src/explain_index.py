"""Step 5(f) — EXPLAIN ANALYZE before and after indexes for the slowest query.

* The slowest query is taken from ``results/query_timings.json`` (max median).
* ``EXPLAIN ANALYZE`` (text and JSON) is captured before any index exists and
  again after creating the indexes from ``queries/q5f_indexes.sql``.
* The slowest query and every other q5 query are timed before/after
  (median of several runs) so the effect is measured, not assumed.
* A separate in-memory-session side experiment checks whether DuckDB uses an
  ART index at all — on a larger, multi-row-group table — to explain the
  result honestly.  It never touches the warehouse database file.
"""

from __future__ import annotations

import json
import re
import statistics
import tempfile
import time
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from config import OUTPUT_DIR, QUERY_ALTERNATIVES, QUERY_DIR
from db import fetch_df, get_engine, read_query
from run_queries import default_params, discover_queries, used_params
from outputs import write_json

RUNS = 7
TOTAL_TIME_RE = re.compile(r"Total Time:\s*([\d.]+)s")


def explain_analyze(engine, sql: str, params: dict) -> tuple[dict, str]:
    """Return (parsed JSON plan, text plan) for EXPLAIN ANALYZE of ``sql``."""
    with engine.connect() as conn:
        row = conn.execute(
            text("EXPLAIN (ANALYZE, FORMAT JSON) " + sql), params
        ).mappings().one()
        plan_json = json.loads(row["explain_value"])
        text_row = conn.execute(text("EXPLAIN ANALYZE " + sql), params).mappings().one()
        plan_text = text_row["explain_value"]
    return plan_json, plan_text


def summarize_plan(plan_json: dict, plan_text: str) -> dict:
    operators: list[str] = []
    scans: list[dict] = []

    def walk(node: dict) -> None:
        operators.append(node.get("name", "?"))
        if node.get("name") == "SEQ_SCAN":
            info = node.get("extra_info") or {}
            scans.append(
                {
                    "table": info.get("Table"),
                    "scan_type": info.get("Type"),
                    "rows_scanned": node.get("rows_scanned"),
                    "estimated_cardinality": info.get("Estimated Cardinality"),
                    "timing_seconds": node.get("timing"),
                }
            )
        for child in node.get("children", []):
            walk(child)

    for root in plan_json.get("operator", []):
        walk(root)
    match = TOTAL_TIME_RE.search(plan_text)
    return {
        "total_time_text_seconds": float(match.group(1)) if match else None,
        "cpu_time_seconds": plan_json.get("query", {}).get("cpu_time"),
        "total_bytes_read": plan_json.get("io", {}).get("total_bytes_read"),
        "operators_in_order": operators,
        "operator_counts": dict(Counter(operators)),
        "scans": scans,
        "uses_index_scan": any(s.get("scan_type") == "Index Scan" for s in scans),
    }


def time_query(engine, sql: str, params: dict, runs: int = RUNS) -> dict:
    times: list[float] = []
    for _ in range(runs):
        t = time.perf_counter()
        fetch_df(engine, sql, params)
        times.append(round(time.perf_counter() - t, 6))
    return {
        "runs": runs,
        "times_seconds": times,
        "median_seconds": round(statistics.median(times), 6),
        "min_seconds": min(times),
        "max_seconds": max(times),
    }


def drop_all_indexes(engine) -> None:
    with engine.begin() as conn:
        for statement in read_index_statements():
            if statement.upper().startswith("DROP INDEX"):
                conn.execute(text(statement))


def read_index_statements() -> list[str]:
    from db import split_sql

    return split_sql((QUERY_DIR / "q5f_indexes.sql").read_text(encoding="utf-8"))


def create_indexes(engine) -> list[dict]:
    created: list[dict] = []
    with engine.begin() as conn:
        for statement in read_index_statements():
            if statement.upper().startswith("CREATE INDEX"):
                t = time.perf_counter()
                conn.execute(text(statement))
                name = statement.split()[2]
                created.append(
                    {
                        "index": name,
                        "statement": statement,
                        "seconds": round(time.perf_counter() - t, 4),
                    }
                )
    return created


def side_index_experiment(rows: int = 9_600_000, batches: int = 12) -> dict:
    """Does DuckDB use an ART index at all?  A throw-away experiment.

    Table ``t(i, v)`` has ``rows`` rows in ``batches`` inserted batches
    (several row groups) and ``i`` is scattered pseudo-randomly over
    10 000 019 values, so min/max zone maps cannot prune row groups.
    Probe: ``WHERE i = 12345`` (one matching row).
    Runs in a temporary database file that is deleted afterwards; the
    warehouse DB is not touched.  On our 25 000-row fact table (one row
    group) the planner keeps a sequential scan for every query.
    """
    import duckdb

    path = Path(tempfile.gettempdir()) / "opencode_w3_index_experiment.duckdb"
    for suffix in ("", ".wal"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            candidate.unlink()
    try:
        con = duckdb.connect(str(path))
        batch = rows // batches
        con.execute("CREATE TABLE t (i BIGINT, v INTEGER)")
        for b in range(batches):
            offset = b * batch
            con.execute(
                f"INSERT INTO t SELECT (range + {offset}) * 48271 % 10000019, "
                f"CAST(random() * 1000 AS INTEGER) FROM range({batch})"
            )
        con.execute("CHECKPOINT")
        row_groups = con.execute(
            "SELECT COUNT(DISTINCT row_group_id) FROM pragma_storage_info('t')"
        ).fetchone()[0]
        q = "SELECT COUNT(*), SUM(v) FROM t WHERE i = 12345"

        def probe() -> dict:
            plan_json = json.loads(
                con.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + q).fetchone()[1]
            )
            scan_type = None

            def walk(node: dict) -> None:
                nonlocal scan_type
                if node.get("name") == "SEQ_SCAN":
                    scan_type = (node.get("extra_info") or {}).get("Type")
                for child in node.get("children", []):
                    walk(child)

            walk(plan_json["operator"][0])
            con.execute(q).fetchall()  # warm-up
            wall = []
            for _ in range(5):
                t = time.perf_counter()
                con.execute(q).fetchall()
                wall.append(round(time.perf_counter() - t, 6))
            return {
                "scan_type": scan_type,
                "cpu_time_seconds": plan_json["query"]["cpu_time"],
                "wall_times_seconds": wall,
                "wall_median_seconds": round(statistics.median(wall), 6),
            }

        without_before = probe()
        t = time.perf_counter()
        con.execute("CREATE INDEX idx_t_i ON t (i)")
        con.execute("CHECKPOINT")
        index_seconds = round(time.perf_counter() - t, 4)
        with_index = probe()
        con.execute("DROP INDEX idx_t_i")
        con.execute("CHECKPOINT")
        without_after = probe()
        con.close()
        return {
            "rows": rows,
            "batches": batches,
            "row_groups": int(row_groups),
            "query": q,
            "without_index_before": without_before,
            "with_index": with_index,
            "without_index_after": without_after,
            "index_seconds": index_seconds,
            "speedup_with_index": round(
                without_before["wall_median_seconds"] / with_index["wall_median_seconds"], 2
            )
            if with_index["wall_median_seconds"] > 0
            else None,
        }
    finally:
        for suffix in ("", ".wal"):
            candidate = Path(str(path) + suffix)
            if candidate.exists():
                try:
                    candidate.unlink()
                except OSError:
                    pass


def main() -> dict:
    timings_path = OUTPUT_DIR / "query_timings.json"
    if not timings_path.exists():
        raise SystemExit("run src/run_queries.py first (results/query_timings.json missing)")
    recorded = json.loads(timings_path.read_text(encoding="utf-8"))
    candidates = [q for q in recorded["queries"] if q["name"] not in QUERY_ALTERNATIVES]
    slowest_entry = max(candidates, key=lambda item: item["median_seconds"])
    slowest = slowest_entry["name"]

    engine = get_engine()
    try:
        params_all = default_params(engine)
        names = discover_queries()
        sqls = {name: read_query(name) for name in names}
        bound = {name: used_params(sqls[name], params_all) for name in names}
        slowest_sql = sqls[slowest]
        slowest_params = bound[slowest]

        # ---- BEFORE indexes ------------------------------------------------
        drop_all_indexes(engine)
        before_all = {name: time_query(engine, sqls[name], bound[name]) for name in names}
        before_plan_json, before_plan_text = explain_analyze(engine, slowest_sql, slowest_params)
        before_summary = summarize_plan(before_plan_json, before_plan_text)
        (OUTPUT_DIR / "explain_before.txt").write_text(before_plan_text + "\n", encoding="utf-8")
        (OUTPUT_DIR / "explain_before.json").write_text(
            json.dumps(before_plan_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        # ---- CREATE indexes ------------------------------------------------
        created = create_indexes(engine)

        # ---- AFTER indexes -------------------------------------------------
        after_all = {name: time_query(engine, sqls[name], bound[name]) for name in names}
        after_plan_json, after_plan_text = explain_analyze(engine, slowest_sql, slowest_params)
        after_summary = summarize_plan(after_plan_json, after_plan_text)
        (OUTPUT_DIR / "explain_after.txt").write_text(after_plan_text + "\n", encoding="utf-8")
        (OUTPUT_DIR / "explain_after.json").write_text(
            json.dumps(after_plan_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    finally:
        engine.dispose()

    try:
        side = side_index_experiment()
    except Exception as exc:  # pragma: no cover - diagnostic only
        side = {"error": f"{type(exc).__name__}: {exc}"}

    stats = {
        "student_id": "M2026201145",
        "slowest_query": {
            "name": slowest,
            "reason": "highest median in results/query_timings.json among the deliverable q5 queries (comparison variant q5b_rank_alternative excluded)",
            "recorded_median_seconds": slowest_entry["median_seconds"],
            "params": slowest_params,
        },
        "runs_per_measurement": RUNS,
        "before": {
            "slowest_timing": before_all[slowest],
            "plan_summary": before_summary,
            "all_queries_median_seconds": {n: before_all[n]["median_seconds"] for n in names},
        },
        "after": {
            "slowest_timing": after_all[slowest],
            "plan_summary": after_summary,
            "all_queries_median_seconds": {n: after_all[n]["median_seconds"] for n in names},
        },
        "indexes_created": created,
        "plan_changed": before_summary["operator_counts"] != after_summary["operator_counts"],
        "index_scan_used_before": before_summary["uses_index_scan"],
        "index_scan_used_after": after_summary["uses_index_scan"],
        "side_experiment_multi_row_group": side,
        "files": {
            "before_text": "results/explain_before.txt",
            "after_text": "results/explain_after.txt",
            "before_json": "results/explain_before.json",
            "after_json": "results/explain_after.json",
        },
    }
    write_json("explain_index", stats)

    b = stats["before"]["slowest_timing"]
    a = stats["after"]["slowest_timing"]
    print("=== 5(f) EXPLAIN ANALYZE: indeksdən əvvəl / sonra ===")
    print(f"Ən yavaş sorğu: {slowest} (query_timings median {slowest_entry['median_seconds']} s)")
    print(f"Parametrlər: {slowest_params}")
    print(
        f"İndeksdən əvvəl: median {b['median_seconds']} s (min {b['min_seconds']}, max {b['max_seconds']}); "
        f"plan Total Time {before_summary['total_time_text_seconds']} s, CPU {before_summary['cpu_time_seconds']} s"
    )
    print("  operator sayları: " + json.dumps(before_summary["operator_counts"], ensure_ascii=False))
    for scan in before_summary["scans"]:
        print(f"  scan: {scan['table']} → {scan['scan_type']} (rows {scan['rows_scanned']}, est {scan['estimated_cardinality']})")
    print(f"Yaradılan indekslər: " + ", ".join(f"{i['index']} ({i['seconds']} s)" for i in created))
    print(
        f"İndeksdən sonra:  median {a['median_seconds']} s (min {a['min_seconds']}, max {a['max_seconds']}); "
        f"plan Total Time {after_summary['total_time_text_seconds']} s, CPU {after_summary['cpu_time_seconds']} s"
    )
    print("  operator sayları: " + json.dumps(after_summary["operator_counts"], ensure_ascii=False))
    for scan in after_summary["scans"]:
        print(f"  scan: {scan['table']} → {scan['scan_type']} (rows {scan['rows_scanned']}, est {scan['estimated_cardinality']})")
    print(
        f"Plan dəyişdi? {stats['plan_changed']} · Index Scan istifadə olundu? "
        f"əvvəl={stats['index_scan_used_before']} sonra={stats['index_scan_used_after']}"
    )
    print("Bütün q5 sorğuları üzrə median (s) əvvəl → sonra:")
    for n in names:
        print(f"  {n:38s} {before_all[n]['median_seconds']:.6f} → {after_all[n]['median_seconds']:.6f}")
    print("Yan eksperiment (çox row-group-lu böyük cədvəl, ayrıca müvəqqəti baza):")
    if "error" in side:
        print("  alınmadı: " + side["error"])
    else:
        print(
            f"  {side['rows']} sətir, {side['row_groups']} row group; sorğu: {side['query']}"
        )
        for label in ("without_index_before", "with_index", "without_index_after"):
            item = side[label]
            print(
                f"  {label:22s} scan={item['scan_type']:15s} wall median={item['wall_median_seconds']} s "
                f"cpu={item['cpu_time_seconds']} s"
            )
        print(
            f"  indeksin qurulma vaxtı: {side['index_seconds']} s · sürət x{side['speedup_with_index']}"
        )
    return stats


if __name__ == "__main__":
    main()
