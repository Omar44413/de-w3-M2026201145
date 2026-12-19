"""Step 6 — SQL injection demonstration on a LOCAL THROW-AWAY test database.

Two implementations of the same "find branch by name" function:

* ``search_branch_unsafe`` — builds SQL by string concatenation (f-string);
  user input is pasted straight into the WHERE clause.
* ``search_branch_safe``   — SQLAlchemy ``text()`` with a bound parameter
  (``:branch_name``); the input can only ever be a *value*, never SQL code.

All attacks run only against ``data/db/w3_injection_test_2026201145.duckdb``,
a separate disposable test database that is rebuilt from the warehouse before
every attack (so even the stacked ``DROP TABLE`` payload cannot damage the
real warehouse).  The test database is deleted at the end.
"""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL

from config import DB_DIR, OUTPUT_DIR
from db import get_engine
from outputs import to_markdown, write_json

TEST_DB_PATH = DB_DIR / "w3_injection_test_2026201145.duckdb"

# Intentionally written as ONE line, the way string-concatenated SQL usually is
# built in application code; a "--" payload then comments out everything after
# the injected point (including the closing quote and ORDER BY).
UNSAFE_TEMPLATE = (
    "SELECT b.branch_key, b.branch_name, "
    "(SELECT COUNT(*) FROM fact_event AS f WHERE f.branch_key = b.branch_key) AS events, "
    "(SELECT CAST(ROUND(SUM(f.revenue), 2) AS DECIMAL(14, 2)) FROM fact_event AS f WHERE f.branch_key = b.branch_key) AS revenue "
    "FROM dim_branch AS b WHERE b.branch_name = '{user_input}' ORDER BY b.branch_key"
)

SAFE_SQL = """SELECT b.branch_key,
       b.branch_name,
       (SELECT COUNT(*) FROM fact_event AS f WHERE f.branch_key = b.branch_key) AS events,
       (SELECT CAST(ROUND(SUM(f.revenue), 2) AS DECIMAL(14, 2)) FROM fact_event AS f WHERE f.branch_key = b.branch_key) AS revenue
FROM dim_branch AS b
WHERE b.branch_name = :branch_name
ORDER BY b.branch_key"""

# (id, label, payload) — normal lookup first, then attacks.
PAYLOADS: list[tuple[str, str, str]] = [
    ("normal", "Adi axtarış (nəzarət)", "Xətai"),
    ("or_tautology", "OR tautologiyası: bütün filialları qaytarır", "Xətai' OR '1'='1"),
    ("comment_tautology", "OR tautologiyası + şərh:", "Xətai' OR '1'='1' --"),
    (
        "union_leak",
        "UNION ALL ilə saxta sətir (HACKED)",
        "Xətai' UNION ALL SELECT 999, 'HACKED', 0, CAST(0 AS DECIMAL(14, 2)) --",
    ),
    (
        "blind_false",
        "Boolean-blind oracle: şərti yalan edir (nəticə boş)",
        "Xətai' AND 1=0 --",
    ),
    (
        "stacked_drop",
        "Stacked query: test bazasında dim_branch cədvəlini silir",
        "Xətai'; DROP TABLE dim_branch; --",
    ),
]


def _unlink_test_db() -> None:
    for suffix in ("", ".wal"):
        path = type(TEST_DB_PATH)(str(TEST_DB_PATH) + suffix)
        if path.exists():
            path.unlink()


def _export_parquet(src_engine: Engine) -> tuple[Path, Path]:
    """Export the two tables needed by the test DB to temporary Parquet files.

    (DuckDB cannot ATTACH the same database file twice, so the disposable test
    database is populated from temporary Parquet exports instead.)
    """
    tmp_dir = Path(tempfile.gettempdir()) / "opencode_w3_injection"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    p_branch = tmp_dir / "dim_branch.parquet"
    p_fact = tmp_dir / "fact_event.parquet"
    with src_engine.begin() as conn:
        conn.exec_driver_sql(
            f"COPY (SELECT branch_key, branch_name FROM dim_branch) "
            f"TO '{p_branch.as_posix()}' (FORMAT PARQUET)"
        )
        conn.exec_driver_sql(
            f"COPY (SELECT event_id, branch_key, revenue FROM fact_event) "
            f"TO '{p_fact.as_posix()}' (FORMAT PARQUET)"
        )
    return p_branch, p_fact


def build_test_db(src_engine: Engine) -> Engine:
    """Recreate the disposable test DB with copies of dim_branch and fact_event."""
    _unlink_test_db()
    with src_engine.connect() as conn:
        n_branches = int(conn.execute(text("SELECT COUNT(*) FROM dim_branch")).scalar_one())
        n_facts = int(conn.execute(text("SELECT COUNT(*) FROM fact_event")).scalar_one())
    p_branch, p_fact = _export_parquet(src_engine)
    test_engine = create_engine(URL.create("duckdb", database=str(TEST_DB_PATH)))
    with test_engine.begin() as conn:
        conn.exec_driver_sql(
            f"CREATE TABLE dim_branch AS SELECT * FROM read_parquet('{p_branch.as_posix()}')"
        )
        conn.exec_driver_sql(
            f"CREATE TABLE fact_event AS SELECT * FROM read_parquet('{p_fact.as_posix()}')"
        )
        b = int(conn.execute(text("SELECT COUNT(*) FROM dim_branch")).scalar_one())
        f = int(conn.execute(text("SELECT COUNT(*) FROM fact_event")).scalar_one())
    if (b, f) != (n_branches, n_facts):
        raise RuntimeError(f"test DB copy mismatch: branches {b}/{n_branches}, facts {f}/{n_facts}")
    return test_engine


def search_branch_unsafe(engine: Engine, branch_name: str) -> tuple[str, list[dict], bool]:
    """VULNERABLE: SQL built by string concatenation.

    Returns (rendered_sql, rows, hit_error).
    """
    sql = UNSAFE_TEMPLATE.format(user_input=branch_name)
    try:
        # engine.begin(): the vulnerable function commits like a typical app
        with engine.begin() as conn:
            result = conn.exec_driver_sql(sql)
            rows = [dict(r) for r in result.mappings().all()] if result.returns_rows else []
        return sql, rows, False
    except Exception:  # pragma: no cover - only if a payload is syntactically invalid
        return sql, [], True


def search_branch_safe(engine: Engine, branch_name: str) -> tuple[list[dict], bool]:
    """SAFE: parameterised query; the input is bound as a value."""
    try:
        with engine.connect() as conn:
            result = conn.execute(text(SAFE_SQL), {"branch_name": branch_name})
            rows = [dict(r) for r in result.mappings().all()]
        return rows, False
    except Exception:  # pragma: no cover
        return [], True


def list_tables(engine: Engine) -> list[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT table_name FROM duckdb_tables() "
                "WHERE schema_name = 'main' AND database_name = current_database() "
                "ORDER BY table_name"
            )
        ).scalars().all()
    return [str(r) for r in rows]


def _json_rows(rows: list[dict]) -> list[dict]:
    out = []
    for row in rows:
        out.append(
            {
                "branch_key": int(row["branch_key"]),
                "branch_name": str(row["branch_name"]),
                "events": int(row["events"]),
                "revenue": float(row["revenue"]),
            }
        )
    return out


def main() -> dict:
    t0 = time.perf_counter()
    src_engine = get_engine()
    results: list[dict] = []
    try:
        # ------------------------------------------------------------ normal baseline
        test_engine = build_test_db(src_engine)
        try:
            unsafe_sql, unsafe_rows, unsafe_err = search_branch_unsafe(test_engine, PAYLOADS[0][2])
            tables_after_unsafe = list_tables(test_engine)
        finally:
            test_engine.dispose()
        test_engine = build_test_db(src_engine)
        try:
            safe_rows, safe_err = search_branch_safe(test_engine, PAYLOADS[0][2])
            safe_template_sql = str(
                text(SAFE_SQL).compile(dialect=test_engine.dialect)
            )
        finally:
            test_engine.dispose()
        baseline_unsafe = _json_rows(unsafe_rows)
        baseline_safe = _json_rows(safe_rows)
        results.append(
            {
                "id": PAYLOADS[0][0],
                "label": PAYLOADS[0][1],
                "payload": PAYLOADS[0][2],
                "is_attack": False,
                "unsafe": {
                    "sql": unsafe_sql,
                    "rows": baseline_unsafe,
                    "row_count": len(baseline_unsafe),
                    "error": unsafe_err,
                    "tables_after": tables_after_unsafe,
                },
                "safe": {
                    "sql": safe_template_sql,
                    "rows": baseline_safe,
                    "row_count": len(baseline_safe),
                    "error": safe_err,
                    "tables_after": ["dim_branch", "fact_event"],
                },
                "unsafe_injection_worked": False,
                "safe_blocked": baseline_safe == baseline_unsafe and not safe_err,
            }
        )

        # ------------------------------------------------------------ attacks
        for attack_id, label, payload in PAYLOADS[1:]:
            # --- vulnerable function ---
            test_engine = build_test_db(src_engine)
            try:
                unsafe_sql, unsafe_rows, unsafe_err = search_branch_unsafe(test_engine, payload)
                tables_after_unsafe = list_tables(test_engine)
            finally:
                test_engine.dispose()
            unsafe_json = _json_rows(unsafe_rows)
            schema_changed = "dim_branch" not in tables_after_unsafe

            # --- parameterised function (fresh copy of the test DB) ---
            test_engine = build_test_db(src_engine)
            try:
                safe_rows, safe_err = search_branch_safe(test_engine, payload)
                tables_after_safe = list_tables(test_engine)
            finally:
                test_engine.dispose()
            safe_json = _json_rows(safe_rows)

            worked = (unsafe_err is False) and (
                unsafe_json != baseline_unsafe or schema_changed
            )
            blocked = (safe_err is False) and (safe_json == [] or safe_json == baseline_safe) and (
                "dim_branch" in tables_after_safe
            )
            results.append(
                {
                    "id": attack_id,
                    "label": label,
                    "payload": payload,
                    "is_attack": True,
                    "unsafe": {
                        "sql": unsafe_sql,
                        "rows": unsafe_json,
                        "row_count": len(unsafe_json),
                        "unique_branch_names": sorted({r["branch_name"] for r in unsafe_json}),
                        "error": unsafe_err,
                        "tables_after": tables_after_unsafe,
                        "schema_changed": schema_changed,
                    },
                    "safe": {
                        "sql": safe_template_sql,
                        "rows": safe_json,
                        "row_count": len(safe_json),
                        "error": safe_err,
                        "tables_after": tables_after_safe,
                        "schema_changed": "dim_branch" not in tables_after_safe,
                    },
                    "unsafe_injection_worked": bool(worked),
                    "safe_blocked": bool(blocked),
                }
            )
    finally:
        src_engine.dispose()
        _unlink_test_db()

    attacks = [r for r in results if r["is_attack"]]
    summary = {
        "attacks_total": len(attacks),
        "attacks_worked_on_unsafe": sum(1 for r in attacks if r["unsafe_injection_worked"]),
        "attacks_blocked_by_safe": sum(1 for r in attacks if r["safe_blocked"]),
        "test_db_deleted": not TEST_DB_PATH.exists(),
    }
    payload = {
        "student_id": "M2026201145",
        "test_database": "data/db/w3_injection_test_2026201145.duckdb (lokal, birdəfəlik, silindi)",
        "safe_sql_template": SAFE_SQL,
        "summary": summary,
        "cases": results,
        "seconds": round(time.perf_counter() - t0, 4),
    }
    write_json("injection", payload)

    lines = [
        "# 6) SQL injection — köhnə (concat) vs parametrləşdirilmiş sorğu",
        "",
        "- Test bazası: `data/db/w3_injection_test_2026201145.duckdb` (hər hücumdan əvvəl yenidən qurulur, sonda silinir)",
        f"- Hücumlar: {summary['attacks_total']}, işləyən (unsafe): {summary['attacks_worked_on_unsafe']}, bloklanan (safe): {summary['attacks_blocked_by_safe']}",
        "",
        "| id | payload | unsafe sətir | unsafe nəticə | safe sətir | safe nəticə |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        u, s = r["unsafe"], r["safe"]
        u_desc = ", ".join(u.get("unique_branch_names", [x["branch_name"] for x in u["rows"]])) or "—"
        if u.get("schema_changed"):
            u_desc += " · dim_branch SİLİNDİ"
        s_desc = ", ".join(x["branch_name"] for x in s["rows"]) or "0 sətir"
        if s.get("schema_changed"):
            s_desc += " · sxem dəyişdi"
        lines.append(
            f"| {r['id']} | `{r['payload']}` | {u['row_count']} | {u_desc} | {s['row_count']} | {s_desc} |"
        )
    lines += [
        "",
        "## Təhlükəsiz (parametrləşdirilmiş) sorğu şablonu",
        "",
        "```sql",
        SAFE_SQL,
        "```",
        "",
        "SQLAlchemy `text()` bu sorğunu DuckDB-yə hazırlanmış ifadə (prepared statement) kimi göndərir;",
        "`:branch_name` yerinə istifadəçi mətni yalnız **dəyər** kimi bağlanır, SQL kodu kimi icra olunmur.",
        "",
    ]
    (OUTPUT_DIR / "injection.md").write_text("\n".join(lines), encoding="utf-8")

    # ------------------------------------------------------------ console
    print("=== 6) SQL injection: string concatenation vs parametrləşdirilmiş sorğu ===")
    print(f"Test bazası (lokal, birdəfəlik): {TEST_DB_PATH.name}")
    for r in results:
        u, s = r["unsafe"], r["safe"]
        print()
        print(f"[{r['id']}] {r['label']}")
        print(f"  payload: {r['payload']!r}")
        print(f"  UNSAFE SQL: ... WHERE b.branch_name = '{r['payload']}' ...")
        u_names = [x["branch_name"] for x in u["rows"]]
        print(f"  unsafe → {u['row_count']} sətir: {u_names}" + (" · dim_branch SİLİNDİ" if u.get("schema_changed") else ""))
        s_names = [x["branch_name"] for x in s["rows"]]
        print(f"  safe   → {s['row_count']} sətir: {s_names}")
        if r["is_attack"]:
            print(
                f"  nəticə: unsafe injection {'İŞLƏDİ' if r['unsafe_injection_worked'] else 'işləmədi'} · "
                f"safe {'BLOKLADI' if r['safe_blocked'] else 'bloklamadı'}"
            )
    print()
    print(
        "Xülasə: hücumlar {attacks_total} · unsafe işləyən {attacks_worked_on_unsafe} · "
        "safe bloklanan {attacks_blocked_by_safe} · test bazası silindi: {test_db_deleted}".format(**summary)
    )
    if summary["attacks_worked_on_unsafe"] != summary["attacks_total"] or summary["attacks_blocked_by_safe"] != summary["attacks_total"]:
        raise SystemExit(f"unexpected injection outcome: {summary}")
    return payload


if __name__ == "__main__":
    main()
