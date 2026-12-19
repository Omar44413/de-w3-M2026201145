"""Full reproducible rebuild of the Week 3 warehouse and every result file.

Usage:  python run_all.py

Steps run as separate processes in this order:
  1. src/validate_raw.py   — profile raw CSVs (47 checks)
  2. src/load_dims.py      — drop DB, create schema, load dim_date/branch/item/person
  3. src/scd2.py           — apply changes to dim_person (SCD Type 2) + query 4
  4. src/load_fact.py      — load fact_event (point-in-time join) + benchmark
  5. src/run_queries.py    — analytical queries 5a–5e (bound parameters)
  6. src/explain_index.py  — EXPLAIN ANALYZE before/after indexes (5f)
  7. src/injection.py      — SQL injection demo on a disposable local DB
  8. src/checks.py         — 87 integrity checks

The combined output is written to results/run_all.log (steps 1–8 write their
own JSON/MD/CSV artefacts under results/).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"

STEPS: list[tuple[str, list[str]]] = [
    ("validate_raw", ["src/validate_raw.py"]),
    ("load_dims", ["src/load_dims.py"]),
    ("scd2", ["src/scd2.py"]),
    ("load_fact", ["src/load_fact.py"]),
    ("run_queries", ["src/run_queries.py"]),
    ("explain_index", ["src/explain_index.py"]),
    ("injection", ["src/injection.py"]),
    ("checks", ["src/checks.py"]),
]


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONHASHSEED": "0",
    }
    log_lines: list[str] = []
    summary: list[dict] = []
    started_all = time.perf_counter()

    header = f"python run_all.py — started {time.strftime('%Y-%m-%d %H:%M:%S')}"
    print(header)
    log_lines.append(header)

    for index, (name, argv) in enumerate(STEPS, start=1):
        cmd = [sys.executable, *argv]
        line = f"\n########## STEP {index}/{len(STEPS)}: {name} — {' '.join(['python', *argv])} ##########"
        print(line)
        log_lines.append(line)
        t = time.perf_counter()
        proc = subprocess.run(
            cmd,
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        seconds = round(time.perf_counter() - t, 3)
        output = proc.stdout.decode("utf-8", errors="replace")
        sys.stdout.write(output)
        if not output.endswith("\n"):
            output += "\n"
        log_lines.append(output.rstrip("\n"))
        log_lines.append(f"########## {name}: exit={proc.returncode} ({seconds} s) ##########")
        summary.append(
            {
                "step": name,
                "command": " ".join(["python", *argv]),
                "exit_code": proc.returncode,
                "seconds": seconds,
            }
        )
        if proc.returncode != 0:
            print(f"\nSTEP {name} FAILED with exit code {proc.returncode}")
            log_lines.append(f"FAILED at step {name}")
            break

    total = round(time.perf_counter() - started_all, 2)
    ok = all(item["exit_code"] == 0 for item in summary) and len(summary) == len(STEPS)
    footer = f"\n========== {'ALL STEPS OK' if ok else 'FAILED'} — {len(summary)}/{len(STEPS)} steps, total {total} s =========="
    print(footer)
    log_lines.append(footer)
    (RESULTS / "run_all.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    (RESULTS / "run_all_summary.json").write_text(
        json.dumps(
            {
                "student_id": "M2026201145",
                "ok": ok,
                "total_seconds": total,
                "steps": summary,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
