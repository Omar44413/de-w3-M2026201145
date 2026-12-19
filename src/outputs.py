"""Save query results as CSV, Markdown and (optionally) JSON in results/."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from config import OUTPUT_DIR


def to_markdown(df: pd.DataFrame, max_rows: int | None = None) -> str:
    """Render a DataFrame as a GitHub-flavoured Markdown table."""
    view = df if max_rows is None else df.head(max_rows)
    headers = [str(c) for c in view.columns]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in view.itertuples(index=False):
        cells = []
        for value in row:
            if value is None or (isinstance(value, float) and pd.isna(value)):
                cells.append("NULL")
            elif hasattr(value, "strftime"):
                cells.append(value.strftime("%Y-%m-%d"))
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    return "\n".join(lines)


def save_frames(name: str, frames: dict[str, pd.DataFrame]) -> dict[str, str]:
    """Save primary ``frames['main']`` plus any extra frames as CSV and MD."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {}
    for key, df in frames.items():
        stem = name if key == "main" else f"{name}_{key}"
        csv_path: Path = OUTPUT_DIR / f"{stem}.csv"
        df.to_csv(csv_path, index=False, encoding="utf-8")
        paths[f"{stem}.csv"] = str(csv_path.relative_to(OUTPUT_DIR.parent))
    return paths


def write_markdown(name: str, title: str, df: pd.DataFrame, meta: list[str] | None = None) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    parts = [f"# {title}", ""]
    if meta:
        parts.extend(f"- {line}" for line in meta)
        parts.append("")
    parts.append(to_markdown(df))
    parts.append("")
    path = OUTPUT_DIR / f"{name}.md"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def write_json(name: str, payload: object) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"{name}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    return path
