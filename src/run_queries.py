"""Run analytical queries in queries/q5*.sql with bound parameters.

Each query is a separate ``.sql`` file; SQLAlchemy ``text()`` binds
``:year``, ``:top_n`` and ``:since`` as real statement parameters (no string
formatting).  Results go to ``results/<name>.csv`` and ``results/<name>.md``;
median execution times go to ``results/query_timings.json``.
"""

from __future__ import annotations

import json
import statistics
import time

from sqlalchemy import Engine

from config import OUTPUT_DIR, QUERY_DIR
from db import fetch_df, fetch_scalar, get_engine, read_query
from outputs import to_markdown, write_json

REPEATS = 3

TITLES = {
    "q5a_branch_monthly": "5(a) Filiallar üzrə aylıq hadisə sayı və gəlir (CTE)",
    "q5b_top3_items_monthly": "5(b) Hər ay üçün TOP-3 film — DENSE_RANK + QUALIFY",
    "q5b_rank_alternative": "5(b) alternativ — eyni hesablama RANK ilə (müqayisə)",
    "q5c_branch_monthly_growth": "5(c) Filiallar üzrə aylıq gəlir artımı % — LAG",
    "q5d_unused_items": "5(d) Heç vaxt istifadə olunmamış filmlər — anti-join",
    "q5d_unused_items_since": "5(d) :since tarixindən sonra istifadə olunmamış filmlər — anti-join",
    "q5e_scd2_vs_scd1_branch_revenue": "5(e) Filiallar üzrə gəlir: SCD2 (tarixi versiya) vs SCD1 (cari filial)",
}


def discover_queries(exclude_prefix: str = "q5f") -> list[str]:
    return sorted(
        path.stem for path in QUERY_DIR.glob("q5*.sql") if not path.name.startswith(exclude_prefix)
    )


def default_params(engine: Engine) -> dict:
    """Report parameters taken from the warehouse itself (not hard-coded)."""
    year = int(fetch_scalar(engine, "SELECT MAX(year) FROM dim_date"))
    # :since — pəncərənin başlanğıcı: son 14 gün (max tarix − 13 gün, daxil olmaqla)
    since = str(
        fetch_scalar(engine, "SELECT CAST(MAX(full_date) - INTERVAL 13 DAY AS DATE) FROM dim_date")
    )
    return {"year": year, "top_n": 3, "since": since}


def used_params(sql: str, params: dict) -> dict:
    return {key: value for key, value in params.items() if f":{key}" in sql}


def run_one(engine: Engine, name: str, params: dict, repeats: int = REPEATS) -> dict:
    sql = read_query(name)
    bound = used_params(sql, params)
    times: list[float] = []
    df = None
    for _ in range(repeats):
        t = time.perf_counter()
        df = fetch_df(engine, sql, bound)
        times.append(round(time.perf_counter() - t, 6))
    assert df is not None
    median = round(statistics.median(times), 6)

    df.to_csv(OUTPUT_DIR / f"{name}.csv", index=False, encoding="utf-8")
    title = TITLES.get(name, name)
    meta = [
        f"SQL: `queries/{name}.sql`",
        f"Parametrlər (bind): `{json.dumps(bound, ensure_ascii=False)}`",
        f"Sətir sayı: {len(df)} · median icra vaxtı: {median} s ({repeats} ölçmə: {times})",
    ]
    md = [f"# {title}", ""] + [f"- {line}" for line in meta] + ["", to_markdown(df), ""]
    (OUTPUT_DIR / f"{name}.md").write_text("\n".join(md), encoding="utf-8")
    return {
        "name": name,
        "title": title,
        "rows": int(len(df)),
        "columns": [str(c) for c in df.columns],
        "params": bound,
        "runs": repeats,
        "times_seconds": times,
        "median_seconds": median,
        "min_seconds": min(times),
        "max_seconds": max(times),
    }


def main(names: list[str] | None = None, print_rows: int = 14) -> dict:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    timings_path = OUTPUT_DIR / "query_timings.json"
    existing: dict[str, dict] = {}
    if timings_path.exists():
        try:
            for item in json.loads(timings_path.read_text(encoding="utf-8")).get("queries", []):
                existing[item["name"]] = item
        except (ValueError, KeyError):
            existing = {}
    try:
        params = default_params(engine)
        all_names = discover_queries()
        selected = names or all_names
        for name in selected:
            if name not in all_names:
                raise SystemExit(f"unknown or excluded query: {name}")
        timings: list[dict] = []
        print("=== 5. Analitik SQL sorğuları (DuckDB, SQLAlchemy text(), bind parametrlər) ===")
        print(f"Parametrlər: {json.dumps(params, ensure_ascii=False)}")
        for name in selected:
            stat = run_one(engine, name, params)
            timings.append(stat)
            existing[name] = stat
            df = fetch_df(engine, read_query(name), stat["params"])
            print()
            print(f"[{name}] {stat['rows']} sətir · median {stat['median_seconds']} s")
            print(f"  parametrlər: {json.dumps(stat['params'], ensure_ascii=False)}")
            shown = df.head(print_rows).to_string(index=False)
            print(shown)
            if stat["rows"] > print_rows:
                print(f"  ... ({stat['rows'] - print_rows} sətir daha; tam cədvəl results/{name}.csv)")
        ordered = [existing[n] for n in all_names if n in existing]
        write_json(
            "query_timings",
            {
                "student_id": "M2026201145",
                "database": "DuckDB (SQLAlchemy)",
                "repeats": REPEATS,
                "params": params,
                "queries": ordered,
            },
        )
    finally:
        engine.dispose()
    slowest = max(timings, key=lambda item: item["median_seconds"]) if timings else None
    if slowest:
        print()
        print(f"Ən yavaş sorğu: {slowest['name']} — median {slowest['median_seconds']} s")
    return {"timings": timings}


if __name__ == "__main__":
    import sys

    main(sys.argv[1:] or None)
