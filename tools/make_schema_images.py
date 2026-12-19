"""Draw the star-schema diagram in two forms.

* ``schema.png``      — clean digital diagram for the README;
* ``schema_hand.png`` — hand-drawn-style diagram on paper texture with the
  student's name, ID and date in the corner.

The assignment asks for a schema drawn by hand on paper and photographed. In
this environment there is no camera/paper, therefore ``schema_hand.png`` is a
programmatic hand-drawn-style rendering (disclosed in AI_USAGE.md and REPORT.md).
Both images are generated from the same layout description.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
STUDENT_NAME = "Ömər Əfəndi"
STUDENT_ID = "M2026201145"
GROUP = "M656a"
HAND_DATE = "19.12.2026"

W, H = 2000, 1500
# Segoe Print / Ink Free have no Azerbaijani schwa (Ə/ə); those two glyphs come
# from Segoe UI Italic so the text remains readable.
MISSING_IN_HAND = "Əə"

TABLES = {
    "dim_date": {
        "title": "dim_date",
        "subtitle": "təqvim ölçüsü · 332 sətir",
        "box": (70, 175, 430, 345),
        "cols": [
            ("PK", "date_key  (YYYYMMDD)"),
            ("UK", "full_date"),
            ("", "year, quarter, month"),
            ("", "month_name"),
            ("", "day, day_of_week"),
            ("", "is_weekend"),
        ],
    },
    "dim_person": {
        "title": "dim_person  (SCD 2)",
        "subtitle": "tamaşaçı ölçüsü · 842 versiya",
        "box": (70, 640, 430, 420),
        "cols": [
            ("PK", "person_key"),
            ("", "person_id  (təbii açar)"),
            ("", "name"),
            ("FK", "branch_key → dim_branch"),
            ("", "plan  (standart | premium)"),
            ("", "valid_from"),
            ("", "valid_to (cari: 9999-12-31)"),  # 9999-12-31 = açıq versiya
            ("", "is_current"),
        ],
    },
    "dim_item": {
        "title": "dim_item",
        "subtitle": "film ölçüsü · 300 sətir",
        "box": (1500, 175, 430, 310),
        "cols": [
            ("PK", "item_key"),
            ("UK", "item_id"),
            ("", "title"),
            ("", "category  (A | B | C | D)"),
            ("", "price"),
        ],
    },
    "dim_branch": {
        "title": "dim_branch",
        "subtitle": "filial ölçüsü · 3 sətir",
        "box": (1500, 660, 430, 190),
        "cols": [
            ("PK", "branch_key"),
            ("UK", "branch_name"),
        ],
    },
    "fact_event": {
        "title": "fact_event",
        "subtitle": "FAKT · 25 000 sətir",
        "box": (760, 320, 480, 430),
        "cols": [
            ("PK", "event_id"),
            ("FK", "date_key → dim_date"),
            ("FK", "person_key → dim_person"),
            ("FK", "item_key → dim_item"),
            ("FK", "branch_key → dim_branch"),
            ("", "quantity  (1–4)"),
            ("", "unit_price"),
            ("", "revenue = quantity × unit_price"),
        ],
    },
}

# (dimension name, relationship label)
RELATIONSHIPS = [
    ("dim_date", "1 : N · date_key"),
    ("dim_person", "1 : N · person_key"),
    ("dim_item", "1 : N · item_key"),
    ("dim_branch", "1 : N · branch_key"),
]

LEGEND_TEXT = "PK — əsas açar   ·   FK — xarici açar   ·   UK — unikal   ·   1 : N — bir-çoxlu"


def font(path_candidates: list[str], size: int) -> ImageFont.FreeTypeFont:
    for candidate in path_candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    raise FileNotFoundError(path_candidates)


def hand_fonts() -> dict[str, ImageFont.FreeTypeFont]:
    regular = [r"C:\Windows\Fonts\segoepr.ttf"]
    bold = [r"C:\Windows\Fonts\segoeprb.ttf", r"C:\Windows\Fonts\segoepr.ttf"]
    script = [r"C:\Windows\Fonts\Inkfree.ttf", r"C:\Windows\Fonts\segoepr.ttf"]
    fallback = [r"C:\Windows\Fonts\segoeuii.ttf", r"C:\Windows\Fonts\segoeui.ttf"]
    return {
        "title": font(script, 56),
        "subtitle": font(bold, 26),
        "head": font(bold, 35),
        "sub": font(regular, 23),
        "col": font(regular, 24),
        "tag": font(bold, 21),
        "label": font(regular, 22),
        "grain": font(regular, 25),
        "legend": font(regular, 23),
        "sign": font(script, 50),
        "sign_small": font(script, 42),
        "fallback": font(fallback, 46),
        "fallback_small": font(fallback, 24),
    }


def clean_fonts() -> dict[str, ImageFont.FreeTypeFont]:
    sans = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    sans_b = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
    return {
        "title": font(sans_b, 48),
        "subtitle": font(sans, 26),
        "head": font(sans_b, 29),
        "sub": font(sans, 20),
        "col": font(sans, 22),
        "tag": font(sans_b, 17),
        "label": font(sans, 20),
        "grain": font(sans, 23),
        "legend": font(sans, 20),
    }


def box_xy(table: dict) -> tuple[int, int, int, int]:
    x, y, w, h = table["box"]
    return x, y, x + w, y + h


def fact_edge_point(dim_name: str) -> tuple[float, float, float, float]:
    """Return (dim_x, dim_y, fact_x, fact_y) for the connector."""
    dx0, dy0, dx1, dy1 = box_xy(TABLES[dim_name])
    fx0, fy0, fx1, fy1 = box_xy(TABLES["fact_event"])
    if dim_name == "dim_date":
        return dx1, dy0 + 170, fx0, fy0 + 105
    if dim_name == "dim_person":
        return dx1, dy0 + 150, fx0, fy1 - 130
    if dim_name == "dim_item":
        return dx0, dy0 + 150, fx1, fy0 + 105
    if dim_name == "dim_branch":
        return dx0, dy0 + 95, fx1, fy1 - 130
    raise KeyError(dim_name)


def label_anchor(dim_name: str, offset: float = 36.0) -> tuple[float, float]:
    """A point above the connector where its cardinality label fits."""
    dx, dy, fx, fy = fact_edge_point(dim_name)
    ux, uy = fx - dx, fy - dy
    length = math.hypot(ux, uy)
    ux, uy = ux / length, uy / length
    nx, ny = -uy, ux
    if ny > 0:
        nx, ny = -nx, -ny
    t = 0.32 if dim_name in ("dim_date", "dim_person") else 0.64
    return dx + (fx - dx) * t + nx * offset, dy + (fy - dy) * t + ny * offset


# --------------------------------------------------------------------------
# Hand-drawn-style rendering
# --------------------------------------------------------------------------
def paper_background(seed: int = 20261219) -> Image.Image:
    rng = np.random.default_rng(seed)
    base = np.empty((H, W, 3), dtype=np.float32)
    base[..., 0] = 248
    base[..., 1] = 245
    base[..., 2] = 235
    noise = rng.normal(0, 2.6, size=(H, W, 1))
    base = np.clip(base + noise, 0, 255).astype(np.uint8)
    image = Image.fromarray(base, "RGB")
    draw = ImageDraw.Draw(image)
    for y in range(120, H, 52):
        draw.line([(0, y), (W, y)], fill=(232, 235, 240), width=1)
    draw.line([(118, 0), (118, H)], fill=(240, 205, 200), width=2)
    return image


def mixed_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    primary: ImageFont.FreeTypeFont,
    fallback: ImageFont.FreeTypeFont | None,
    fill: tuple[int, int, int],
    rnd: random.Random | None = None,
    bold: bool = False,
) -> float:
    """Draw text using ``fallback`` for glyphs missing in the hand font."""
    x = xy[0] + (rnd.uniform(-1.2, 1.2) if rnd else 0.0)
    y = xy[1] + (rnd.uniform(-1.2, 1.2) if rnd else 0.0)
    start_x = x
    for ch in text:
        fg = fill
        if fallback is not None and ch in MISSING_IN_HAND:
            fnt = fallback
            dy = 1.0
        else:
            fnt = primary
            dy = 0.0
        draw.text((x, y + dy), ch, font=fnt, fill=fg)
        if bold:
            draw.text((x + 1.2, y + dy + 0.6), ch, font=fnt, fill=fg)
        x += fnt.getlength(ch) + (0.6 if bold else 0.0)
    return x - start_x


def jitter_line(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[float, float]],
    color: tuple[int, int, int],
    width: int,
    rnd: random.Random,
    amp: float = 1.8,
    passes: int = 2,
) -> None:
    for _ in range(passes):
        shifted = [(x + rnd.uniform(-amp, amp), y + rnd.uniform(-amp, amp)) for x, y in points]
        draw.line(shifted, fill=color, width=width, joint="curve")


def hand_box(
    draw: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
    header_h: int,
    ink: tuple[int, int, int],
    rnd: random.Random,
) -> None:
    x0, y0, x1, y1 = rect
    w = 4
    jitter_line(draw, [(x0, y0), (x1, y0)], ink, w, rnd)
    jitter_line(draw, [(x1, y0), (x1, y1)], ink, w, rnd)
    jitter_line(draw, [(x1, y1), (x0, y1)], ink, w, rnd)
    jitter_line(draw, [(x0, y1), (x0, y0)], ink, w, rnd)
    jitter_line(draw, [(x0 + 4, y0 + header_h), (x1 - 4, y0 + header_h)], ink, 3, rnd, amp=2.2)


def hand_table(draw: ImageDraw.ImageDraw, name: str, f: dict, rnd: random.Random) -> None:
    table = TABLES[name]
    x0, y0, x1, y1 = box_xy(table)
    ink = (36, 42, 92)
    header_h = 100
    hand_box(draw, (x0, y0, x1, y1), header_h, ink, rnd)
    mixed_text(draw, (x0 + 22, y0 + 8), table["title"], f["head"], f["fallback"], ink, rnd, bold=True)
    mixed_text(draw, (x0 + 24, y0 + 58), table["subtitle"], f["sub"], f["fallback_small"], (95, 82, 70), rnd)
    y = y0 + header_h + 14
    for tag, col in table["cols"]:
        tag_color = {"PK": (160, 95, 10), "FK": (120, 45, 130), "UK": (40, 105, 120), "": ink}[tag]
        if tag:
            mixed_text(draw, (x0 + 20, y + 1), tag, f["tag"], f["fallback_small"], tag_color, rnd, bold=True)
        mixed_text(draw, (x0 + 70, y), col, f["col"], f["fallback_small"], ink, rnd)
        y += 36


def hand_relationship(draw: ImageDraw.ImageDraw, dim_name: str, label: str, f: dict, rnd: random.Random) -> None:
    ink = (36, 42, 92)
    dx, dy, fx, fy = fact_edge_point(dim_name)
    mx = (dx + fx) / 2 + rnd.uniform(-14, 14)
    my = (dy + fy) / 2 + rnd.uniform(-14, 14)
    jitter_line(draw, [(dx, dy), (mx, my), (fx, fy)], ink, 3, rnd, amp=1.3)

    ux, uy = fx - mx, fy - my
    length = math.hypot(ux, uy)
    ux, uy = ux / length, uy / length
    px, py = -uy, ux
    apex = (fx - 30 * ux, fy - 30 * uy)
    for off in (-15, 0, 15):
        jitter_line(draw, [apex, (fx + off * px, fy + off * py)], ink, 3, rnd, amp=0.8, passes=1)
    tx, ty = dx + 28 * ux, dy + 28 * uy
    jitter_line(draw, [(tx - 11 * px, ty - 11 * py), (tx + 11 * px, ty + 11 * py)], ink, 3, rnd, amp=0.8, passes=1)

    lx, ly = label_anchor(dim_name)
    text_w = sum(f["label"].getlength(ch) for ch in label)
    # paper-coloured patch keeps the connector from running through the text
    draw.rectangle((lx - 8, ly - 2, lx + text_w + 8, ly + 30), fill=(248, 245, 235))
    label_color = (150, 70, 35)
    mixed_text(draw, (lx, ly), label, f["label"], f["fallback_small"], label_color, rnd)


def draw_hand() -> Path:
    rnd = random.Random(2026201145)
    image = paper_background()
    draw = ImageDraw.Draw(image)
    f = hand_fonts()
    ink = (36, 42, 92)

    title = "Həftə 3 · Ulduz sxemi — kinoteatr"
    tw = sum(f["title"].getlength(c) for c in title)
    mixed_text(draw, ((W - tw) / 2 + 20, 20), title, f["title"], f["fallback"], ink, rnd, bold=True)
    jitter_line(draw, [(520, 112), (1480, 110)], (140, 60, 40), 4, rnd, amp=2.5)
    sub = "Domen: kinoteatr  ·  fakt: bilet satışı  ·  ölçülər: tarix, tamaşaçı, film, filial"
    sw = sum(f["subtitle"].getlength(c) for c in sub)
    mixed_text(draw, ((W - sw) / 2, 118), sub, f["subtitle"], f["fallback_small"], (95, 82, 70), rnd)

    for name in ("dim_date", "dim_person", "dim_item", "dim_branch", "fact_event"):
        hand_table(draw, name, f, rnd)
    for dim_name, label in RELATIONSHIPS:
        hand_relationship(draw, dim_name, label, f, rnd)

    # grain note
    gx0, gy0, gx1, gy1 = 520, 1110, 1440, 1295
    hand_box(draw, (gx0, gy0, gx1, gy1), 58, (120, 60, 40), rnd)
    mixed_text(draw, (gx0 + 22, gy0 + 8), "DƏNƏVƏRLİK (GRAIN)", f["subtitle"], f["fallback_small"], (140, 60, 40), rnd, bold=True)
    lines = [
        "1 sətir fact_event = 1 bilet satışı hadisəsi (event_id):",
        "bir tamaşaçı, bir filial, bir tarix, bir film, quantity bilet.",
        "revenue = quantity × unit_price  (CHECK ilə təsdiqlənir)",
    ]
    for i, line in enumerate(lines):
        mixed_text(draw, (gx0 + 24, gy0 + 66 + i * 31), line, f["grain"], f["fallback_small"], ink, rnd)

    # legend
    mixed_text(draw, (72, 1440), LEGEND_TEXT, f["legend"], f["fallback_small"], (95, 82, 70), rnd)

    # Hand-written signature in the corner: name, ID, date
    sx, sy = 1470, 1190
    mixed_text(draw, (sx, sy), STUDENT_NAME, f["sign"], f["fallback"], ink, rnd, bold=True)
    jitter_line(draw, [(sx - 8, sy + 61), (sx + 350, sy + 55)], ink, 3, rnd, amp=2.2)
    mixed_text(draw, (sx + 8, sy + 80), f"ID: {STUDENT_ID}", f["sign_small"], f["fallback"], ink, rnd)
    mixed_text(draw, (sx + 12, sy + 142), HAND_DATE, f["sign_small"], f["fallback"], ink, rnd)
    mixed_text(draw, (sx + 12, sy + 215), f"({GROUP})", f["sub"], f["fallback_small"], (95, 82, 70), rnd)

    out = ROOT / "schema_hand.png"
    image.save(out)
    return out


# --------------------------------------------------------------------------
# Clean digital rendering
# --------------------------------------------------------------------------
def clean_box(draw: ImageDraw.ImageDraw, rect: tuple[int, int, int, int], header_h: int, is_fact: bool) -> None:
    x0, y0, x1, y1 = rect
    border = "#1f3a5f"
    head_fill = "#1f4e79" if is_fact else "#2f6f8f"
    draw.rounded_rectangle(rect, radius=16, fill="#ffffff", outline=border, width=3)
    draw.rounded_rectangle((x0, y0, x1, y0 + header_h), radius=16, fill=head_fill, outline=border, width=3)
    draw.rectangle((x0 + 3, y0 + header_h - 16, x1 - 3, y0 + header_h), fill=head_fill)
    draw.line([(x0, y0 + header_h), (x1, y0 + header_h)], fill=border, width=3)


def clean_table(draw: ImageDraw.ImageDraw, name: str, f: dict) -> None:
    table = TABLES[name]
    x0, y0, x1, y1 = box_xy(table)
    is_fact = name == "fact_event"
    header_h = 92
    clean_box(draw, (x0, y0, x1, y1), header_h, is_fact)
    draw.text((x0 + 20, y0 + 10), table["title"], font=f["head"], fill="#ffffff")
    draw.text((x0 + 21, y0 + 52), table["subtitle"], font=f["sub"], fill="#d7e7f3")
    y = y0 + header_h + 14
    tag_colors = {"PK": "#9a6200", "FK": "#6d2c91", "UK": "#1d6a7a", "": "#27313d"}
    for tag, col in table["cols"]:
        if tag:
            fill = "#f0e6d2" if tag == "PK" else "#eee3f5" if tag == "FK" else "#dceef1"
            draw.rounded_rectangle((x0 + 16, y + 1, x0 + 56, y + 24), radius=6, fill=fill)
            draw.text((x0 + 22, y + 2), tag, font=f["tag"], fill=tag_colors[tag])
        draw.text((x0 + 66, y), col, font=f["col"], fill=tag_colors[tag] if tag == "PK" else "#27313d")
        y += 33


def clean_relationship(draw: ImageDraw.ImageDraw, dim_name: str, label: str, f: dict) -> None:
    color = "#4a5d73"
    dx, dy, fx, fy = fact_edge_point(dim_name)
    draw.line([(dx, dy), (fx, fy)], fill=color, width=3)
    dxu, dyu = fx - dx, fy - dy
    length = math.hypot(dxu, dyu)
    ux, uy = dxu / length, dyu / length
    px, py = -uy, ux
    apex = (fx - 28 * ux, fy - 28 * uy)
    for off in (-15, 0, 15):
        draw.line([apex, (fx + off * px, fy + off * py)], fill=color, width=3)
    tx, ty = dx + 28 * ux, dy + 28 * uy
    draw.line([(tx - 11 * px, ty - 11 * py), (tx + 11 * px, ty + 11 * py)], fill=color, width=3)

    lx, ly = label_anchor(dim_name)
    box = draw.textbbox((0, 0), label, font=f["label"])
    tw, th = box[2] - box[0], box[3] - box[1]
    pad = 7
    draw.rounded_rectangle(
        (lx - tw / 2 - pad, ly - th / 2 - pad, lx + tw / 2 + pad, ly + th / 2 + pad),
        radius=6,
        fill="#f5f8fc",
        outline="#c3cedb",
        width=1,
    )
    draw.text((lx - tw / 2, ly - th / 2 - 2), label, font=f["label"], fill="#3d4f63")


def draw_clean() -> Path:
    image = Image.new("RGB", (W, H), "#f5f8fc")
    draw = ImageDraw.Draw(image)
    f = clean_fonts()

    title = "Həftə 3 — Ulduz sxemi: kinoteatr (bilet satışı)"
    tw = draw.textlength(title, font=f["title"])
    draw.text(((W - tw) / 2, 40), title, font=f["title"], fill="#17324f")
    sub = f"{STUDENT_NAME}  ·  ID: {STUDENT_ID}  ·  Qrup: {GROUP}  ·  DuckDB  ·  {HAND_DATE}"
    sw = draw.textlength(sub, font=f["subtitle"])
    draw.text(((W - sw) / 2, 104), sub, font=f["subtitle"], fill="#4a5d73")

    for name in ("dim_date", "dim_person", "dim_item", "dim_branch", "fact_event"):
        clean_table(draw, name, f)
    for dim_name, label in RELATIONSHIPS:
        clean_relationship(draw, dim_name, label, f)

    # grain note
    gx0, gy0, gx1, gy1 = 520, 1110, 1440, 1250
    draw.rounded_rectangle((gx0, gy0, gx1, gy1), radius=14, fill="#ffffff", outline="#4a5d73", width=2)
    draw.text((gx0 + 22, gy0 + 12), "DƏNƏVƏRLİK (GRAIN)", font=f["subtitle"], fill="#17324f")
    draw.text(
        (gx0 + 24, gy0 + 54),
        "1 sətir fact_event = 1 bilet satışı hadisəsi (event_id): bir tamaşaçı, bir filial,",
        font=f["grain"],
        fill="#27313d",
    )
    draw.text(
        (gx0 + 24, gy0 + 86),
        "bir tarix, bir film, quantity ədəd bilet.  revenue = quantity × unit_price",
        font=f["grain"],
        fill="#27313d",
    )
    draw.text((72, 1440), LEGEND_TEXT, font=f["legend"], fill="#4a5d73")
    draw.text((1450, 1438), f"{STUDENT_NAME} · {STUDENT_ID} · {HAND_DATE}", font=f["subtitle"], fill="#4a5d73")

    out = ROOT / "schema.png"
    image.save(out)
    return out


def main() -> None:
    print(f"wrote {draw_clean().name}")
    print(f"wrote {draw_hand().name}")


if __name__ == "__main__":
    main()
