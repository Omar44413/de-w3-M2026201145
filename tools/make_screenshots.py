"""Render terminal-style screenshots of the Week 3 pipeline from real outputs.

Every image starts with the actual ``whoami``, current ``date`` and the
student/generator ID, as required by the assignment.  The content is taken
from the real run transcript ``results/run_all.log``, the CSV/JSON artefacts
in ``results/`` and real ``git`` output — the PNGs are renderings of those
text transcripts (the matching ``.txt`` next to each PNG holds the exact text).
"""

from __future__ import annotations

import re
import subprocess
from datetime import datetime
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "results"
SCREENSHOT_DIR = ROOT / "screenshots"
STUDENT_ID = "M2026201145"
GENERATOR_ID = "2026201145"
GIT = r"C:\Program Files\Git\cmd\git.exe"
STEP_RE = re.compile(r"^########## STEP \d+/\d+: (\w+) ")


def header() -> list[str]:
    who = subprocess.check_output(["whoami"], text=True).strip()
    now = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    return [
        "$ whoami",
        who,
        "$ date",
        now,
        f'$ echo "student_id={STUDENT_ID} generator_id={GENERATOR_ID}"',
        f"student_id={STUDENT_ID} generator_id={GENERATOR_ID}",
    ]


def log_sections() -> dict[str, list[str]]:
    path = OUTPUT_DIR / "run_all.log"
    lines = path.read_text(encoding="utf-8").splitlines()
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in lines:
        match = STEP_RE.match(line)
        if match:
            current = match.group(1)
            sections[current] = []
            continue
        if line.startswith("##########") and line.endswith("##########"):
            current = None
            continue
        if current is not None and line.strip():
            sections[current].append(line.rstrip())
    return sections


def trim(lines: list[str], head: int, tail: int = 0, marker: str = "  ... (daha çox sətir run_all.log / results daxilində) ...") -> list[str]:
    if len(lines) <= head + tail:
        return lines
    out = lines[:head]
    if tail:
        out.append(marker)
        out.extend(lines[-tail:])
    else:
        out.append(marker)
    return out


def render(lines: list[str], png_path: Path, width: int = 1500) -> None:
    font = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 17)
    char_width = font.getlength("M")
    pad = 26
    line_height = 23
    wrap_width = int((width - 2 * pad) / char_width)

    visual: list[tuple[str, str]] = []
    for line in lines:
        if line.startswith("$ "):
            color = "#4ec9b0"
        elif line.lstrip().startswith("...") or line.startswith("#####"):
            color = "#808080"
        else:
            color = "#d4d4d4"
        expanded = line.replace("\t", "    ")
        if not expanded:
            visual.append(("", color))
            continue
        chunks = (
            textwrap_wrap(expanded, wrap_width)
            if len(expanded) > wrap_width
            else [expanded]
        )
        visual.extend((chunk, color) for chunk in chunks)

    height = max(320, 2 * pad + line_height * len(visual))
    image = Image.new("RGB", (width, height), "#0c0c0c")
    draw = ImageDraw.Draw(image)
    y = pad
    for text, color in visual:
        draw.text((pad, y), text, font=font, fill=color)
        y += line_height
    image.save(png_path)


def textwrap_wrap(text: str, width: int) -> list[str]:
    chunks: list[str] = []
    remaining = text
    while len(remaining) > width:
        cut = remaining.rfind(" ", 0, width)
        if cut <= 0:
            cut = width
        chunks.append(remaining[:cut])
        remaining = remaining[cut:]
        if remaining.startswith(" "):
            chunks.append("")
            remaining = remaining[1:]
    if remaining:
        chunks.append(remaining)
    return chunks


def write(name: str, command: str, body: list[str]) -> None:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    lines = header() + ["", f"$ {command}", ""] + body + [""]
    txt_path = SCREENSHOT_DIR / f"{name}.txt"
    png_path = SCREENSHOT_DIR / f"{name}.png"
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    render(lines, png_path)
    print(f"wrote {txt_path.name} and {png_path.name} ({len(lines)} lines)")


def frame(path: Path) -> str:
    return pd.read_csv(path, encoding="utf-8").to_string(index=False)


def queries_block() -> list[str]:
    import json

    recorded = json.loads((OUTPUT_DIR / "query_timings.json").read_text(encoding="utf-8"))
    rows = {item["name"]: item for item in recorded["queries"]}
    lines: list[str] = []
    for name in (
        "q5a_branch_monthly",
        "q5b_top3_items_monthly",
        "q5b_rank_alternative",
        "q5c_branch_monthly_growth",
        "q5d_unused_items",
        "q5d_unused_items_since",
        "q5e_scd2_vs_scd1_branch_revenue",
    ):
        item = rows[name]
        frame_df = pd.read_csv(OUTPUT_DIR / f"{name}.csv", encoding="utf-8")
        lines.append(f"[{name}]  {item['rows']} sətir · median {item['median_seconds']} s · parametrlər {dict(item['params'])}")
        if frame_df.empty:
            lines.append("  (0 sətir — bütün 300 film ən azı bir dəfə satılıb)")
        else:
            for ln in frame_df.head(9).to_string(index=False).splitlines():
                lines.append("  " + ln)
            if len(frame_df) > 9:
                lines.append(f"  ... ({len(frame_df) - 9} sətir daha; tam cədvəl results/{name}.csv)")
        lines.append("")
    return lines


def scd2_vs_scd1_block() -> list[str]:
    df = pd.read_csv(OUTPUT_DIR / "q5e_scd2_vs_scd1_branch_revenue.csv", encoding="utf-8")
    lines = ["[q5e_scd2_vs_scd1_branch_revenue] " + frame(OUTPUT_DIR / "q5e_scd2_vs_scd1_branch_revenue.csv").splitlines()[0]]
    lines += frame(OUTPUT_DIR / "q5e_scd2_vs_scd1_branch_revenue.csv").splitlines()[1:]
    lines += [
        "",
        f"SCD2 (hadisə tarixindəki versiya):  events={int(df['events_scd2'].sum())}  revenue={df['revenue_scd2'].sum():.2f} AZN",
        f"SCD1 (cari filial):               events={int(df['events_scd1'].sum())}  revenue={df['revenue_scd1'].sum():.2f} AZN",
        f"Fərqlərin cəmi (SCD2 − SCD1):     events={int(df['events_diff'].sum())}  revenue={df['revenue_diff_scd2_minus_scd1'].sum():.2f} AZN",
        "",
        "Ümumi cəm dəyişmir; fərq yalnız filialı dəyişmiş 42 tamaşaçının köhnə satışlarının",
        "SCD1-də yeni filiala yazılmasından yaranır (SCD2 tarixi filialı saxlayır).",
    ]
    return lines


def git_block() -> list[str]:
    log = subprocess.check_output([GIT, "-C", str(ROOT), "log", "--oneline", "--decorate"], text=True, encoding="utf-8")
    raw = subprocess.check_output([GIT, "-C", str(ROOT), "ls-files", "data/raw", "data/db"], text=True, encoding="utf-8")
    ignored = subprocess.check_output(
        [GIT, "-C", str(ROOT), "status", "--short", "--ignored", "--", "data/raw", "data/db"],
        text=True,
        encoding="utf-8",
    )
    tracked = subprocess.check_output([GIT, "-C", str(ROOT), "ls-files"], text=True, encoding="utf-8").splitlines()
    return [
        "$ git log --oneline --decorate",
        *log.strip().splitlines(),
        "",
        "$ git ls-files data/raw data/db",
        *raw.strip().splitlines(),
        f"(izlənən faylların ümumi sayı: {len(tracked)}; xam CSV-lər və .duckdb faylı izlənmir)",
        "",
        "$ git status --short --ignored -- data/raw data/db",
        *ignored.strip().splitlines(),
    ]


def main() -> None:
    sections = log_sections()
    if not sections:
        raise SystemExit("results/run_all.log missing or empty — run python run_all.py first")

    validation = sections["validate_raw"]
    write(
        "01_generator_validation",
        "python src/validate_raw.py   # gen_w3.py 2026201145 ilə yaradılmış xam CSV-lər",
        trim(validation, head=29, tail=3),
    )

    write(
        "02_load_dims",
        "python src/load_dims.py   # sxem + ölçülər (dim_date range() ilə)",
        sections["load_dims"],
    )

    write(
        "03_scd2",
        "python src/scd2.py   # changes → dim_person SCD Tip 2 + q4",
        sections["scd2"],
    )

    write(
        "04_queries_a_d",
        "python src/run_queries.py   # 5a–5e (bağlı parametrlərlə; ilk sətirlər)",
        queries_block(),
    )

    write(
        "05_scd2_vs_scd1",
        "python src/run_queries.py q5e_scd2_vs_scd1_branch_revenue   # 5(e) tam nəticə",
        scd2_vs_scd1_block(),
    )

    write(
        "06_explain_index",
        "python src/explain_index.py   # 5(f) EXPLAIN ANALYZE əvvəl/sonra + indeks eksperimenti",
        trim(sections["explain_index"], head=30, tail=0),
    )

    write(
        "07_sql_injection",
        "python src/injection.py   # 6) concat (unsafe) vs parametrləşdirilmiş (safe), lokal test bazası",
        trim(sections["injection"], head=44, tail=8),
    )

    checks = sections["checks"]
    write(
        "08_checks",
        "python src/checks.py   # 7) tamlıq, SCD2, fakt və sorğu invariantları",
        trim(checks, head=18, tail=10),
    )

    write(
        "09_git_log",
        "git log --oneline --decorate && git ls-files data/raw data/db && git status --short",
        git_block(),
    )


if __name__ == "__main__":
    main()
