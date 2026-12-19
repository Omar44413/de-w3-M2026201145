"""Database helpers: DuckDB via SQLAlchemy, raw-data bootstrap, query loading."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL

from config import (
    CSV_KINDS,
    DB_DIR,
    DB_PATH,
    GENERATOR_ID,
    QUERY_DIR,
    RAW_DIR,
    ROOT,
    SCHEMA_SQL,
    TABLE_NAMES,
    ensure_dirs,
    raw_csv,
)


def ensure_raw_data() -> str:
    """Run the teacher's generator in data/raw if any raw CSV is missing."""
    ensure_dirs()
    paths = [raw_csv(kind) for kind in CSV_KINDS]
    if all(path.exists() for path in paths):
        return "raw CSVs already exist"
    env = {**os.environ, "PYTHONUTF8": "1"}
    proc = subprocess.run(
        [sys.executable, str(ROOT / "gen_w3.py"), GENERATOR_ID],
        cwd=RAW_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    missing = [p.name for p in paths if not p.exists()]
    if missing:
        raise RuntimeError(f"generator did not create: {missing}")
    return proc.stdout.strip()


def get_engine() -> Engine:
    """Create a SQLAlchemy engine for the local DuckDB file."""
    ensure_dirs()
    return create_engine(URL.create("duckdb", database=str(DB_PATH)))


def reset_database() -> None:
    """Delete the rebuildable DuckDB file (idempotent full refresh)."""
    for suffix in ("", ".wal"):
        path = Path(str(DB_PATH) + suffix)
        if path.exists():
            path.unlink()


def split_sql(script: str) -> list[str]:
    """Split a SQL script into statements, ignoring full-line ``--`` comments."""
    lines = [line for line in script.splitlines() if not line.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def execute_script(engine: Engine, script_or_path: str | Path) -> int:
    """Execute every statement of a SQL script in one transaction."""
    if isinstance(script_or_path, Path):
        script = script_or_path.read_text(encoding="utf-8")
    else:
        script = script_or_path
    statements = split_sql(script)
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
    return len(statements)


def create_schema(engine: Engine) -> int:
    return execute_script(engine, SCHEMA_SQL)


def read_query(name: str) -> str:
    """Read queries/<name>.sql as UTF-8 text."""
    return (QUERY_DIR / f"{name}.sql").read_text(encoding="utf-8")


def fetch_df(engine: Engine, sql: str, params: dict | None = None) -> pd.DataFrame:
    """Run a (parameterised) SELECT and return a pandas DataFrame."""
    with engine.connect() as conn:
        result = conn.execute(text(sql), params or {})
        rows = [dict(row) for row in result.mappings().all()]
        return pd.DataFrame(rows, columns=list(result.keys()))


def fetch_scalar(engine: Engine, sql: str, params: dict | None = None):
    with engine.connect() as conn:
        return conn.execute(text(sql), params or {}).scalar()


def table_counts(engine: Engine) -> dict[str, int]:
    """Row counts of all warehouse tables (names are fixed constants)."""
    with engine.connect() as conn:
        return {
            table: int(conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
            for table in TABLE_NAMES
        }
