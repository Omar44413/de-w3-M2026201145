"""Step 1 — profile and validate the four generated raw CSV files.

No row is modified here: this step only discovers the data quality state and
documents facts that later steps rely on (date range, allowed values,
referential integrity, out-of-order/no-op changes).
"""

from __future__ import annotations

import json
import unicodedata

import pandas as pd

from config import (
    CHANGES_CSV,
    EVENTS_CSV,
    ITEMS_CSV,
    OUTPUT_DIR,
    PEOPLE_CSV,
    ensure_dirs,
)
from db import ensure_raw_data

EXPECTED_SHAPES = {
    "people": (800, 4),
    "items": (300, 4),
    "events": (25000, 6),
    "changes": (45, 4),
}
EXPECTED_COLUMNS = {
    "people": ["person_id", "name", "branch", "plan"],
    "items": ["item_id", "title", "category", "price"],
    "events": ["event_id", "person_id", "item_id", "branch", "event_date", "quantity"],
    "changes": ["person_id", "new_branch", "new_plan", "changed_at"],
}


def _json_default(value):
    if hasattr(value, "item"):
        return value.item()
    return str(value)


def load_raw() -> dict[str, pd.DataFrame]:
    return {
        "people": pd.read_csv(PEOPLE_CSV, encoding="utf-8"),
        "items": pd.read_csv(ITEMS_CSV, encoding="utf-8"),
        "events": pd.read_csv(EVENTS_CSV, encoding="utf-8"),
        "changes": pd.read_csv(CHANGES_CSV, encoding="utf-8"),
    }


def build_checks(raw: dict[str, pd.DataFrame]) -> tuple[list[dict], dict]:
    people, items, events, changes = raw["people"], raw["items"], raw["events"], raw["changes"]
    checks: list[dict] = []

    def add(check_id: str, dimension: str, description: str, expected, actual) -> None:
        passed = expected == actual
        checks.append(
            {
                "id": check_id,
                "dimension": dimension,
                "check": description,
                "expected": expected,
                "actual": actual,
                "passed": bool(passed),
            }
        )

    # --- completeness -----------------------------------------------------
    total_missing = int(sum(int(df.isna().sum().sum()) for df in raw.values()))
    add("C1", "tamlıq", "bütün xam fayllarda boş (NA) xanaların sayı", 0, total_missing)

    # --- shape & schema ---------------------------------------------------
    for kind, df in raw.items():
        add(f"S-{kind}", "sxem", f"{kind}: sətir və sütun sayı (shape)", EXPECTED_SHAPES[kind], tuple(df.shape))
        add(f"S-{kind}-cols", "sxem", f"{kind}: sütun adları", EXPECTED_COLUMNS[kind], list(df.columns))

    # --- uniqueness -------------------------------------------------------
    for kind, key in (("people", "person_id"), ("items", "item_id"), ("events", "event_id")):
        df = raw[kind]
        add(f"U-{kind}-key", "unikallıq", f"{kind}.{key}: təkrarlanan açar sayı", 0, int(df[key].duplicated().sum()))
        add(f"U-{kind}-rows", "unikallıq", f"{kind}: tam təkrar sətir sayı", 0, int(df.duplicated().sum()))
    add("U-changes-person", "unikallıq", "changes.person_id: bir şəxsə birdən çox dəyişiklik sətri", 0, int(changes.person_id.duplicated().sum()))
    add("U-changes-rows", "unikallıq", "changes: tam təkrar sətir sayı", 0, int(changes.duplicated().sum()))

    # --- key coverage -----------------------------------------------------
    add("K-people", "düzgünlük", "people.person_id 1..800 ardıcıllığını tam örtür", list(range(1, 801)), sorted(people.person_id.tolist()))
    add("K-items", "düzgünlük", "items.item_id 1..300 ardıcıllığını tam örtür", list(range(1, 301)), sorted(items.item_id.tolist()))
    add("K-events", "düzgünlük", "events.event_id 1..25000 ardıcıllığını tam örtür", list(range(1, 25001)), sorted(events.event_id.tolist()))

    # --- referential integrity -------------------------------------------
    add("R-events-person", "düzgünlük", "events.person_id → people-da olmayan sətirlər", 0, int((~events.person_id.isin(people.person_id)).sum()))
    add("R-events-item", "düzgünlük", "events.item_id → items-də olmayan sətirlər", 0, int((~events.item_id.isin(items.item_id)).sum()))
    add("R-changes-person", "düzgünlük", "changes.person_id → people-da olmayan sətirlər", 0, int((~changes.person_id.isin(people.person_id)).sum()))

    # --- domain values ----------------------------------------------------
    branches = sorted(set(people.branch) | set(events.branch) | set(changes.new_branch))
    add("D-branches", "ardıcıllıq", "kanonik filial adları (3 filial)", ["Nərimanov", "Nəsimi", "Xətai"], branches)
    add("D-events-branch", "ardıcıllıq", "events.branch kənar dəyərləri", 0, int((~events.branch.isin(branches)).sum()))
    add("D-people-branch", "ardıcıllıq", "people.branch kənar dəyərləri", 0, int((~people.branch.isin(branches)).sum()))
    add("D-changes-branch", "ardıcıllıq", "changes.new_branch kənar dəyərləri", 0, int((~changes.new_branch.isin(branches)).sum()))
    allowed_plans = {"standart", "premium"}
    add("D-plans", "ardıcıllıq", "people.plan dəyərləri yalnız standart/premium", 0, int((~people.plan.isin(allowed_plans)).sum()))
    add("D-changes-plans", "ardıcıllıq", "changes.new_plan kənar dəyərləri", 0, int((~changes.new_plan.isin(allowed_plans)).sum()))
    add("D-categories", "ardıcıllıq", "items.category yalnız A/B/C/D", 0, int((~items.category.isin(list("ABCD"))).sum()))
    add("D-quantity", "düzgünlük", "events.quantity 1..4 aralığından kənar sətirlər", 0, int((~events.quantity.between(1, 4)).sum()))
    add("D-price", "düzgünlük", "items.price ≤ 0 olan sətirlər", 0, int((items.price <= 0).sum()))

    # --- dates / timeliness ----------------------------------------------
    event_dates = pd.to_datetime(events.event_date, format="%Y-%m-%d", errors="coerce")
    change_dates = pd.to_datetime(changes.changed_at, format="%Y-%m-%d", errors="coerce")
    add("T-event-date-parse", "düzgünlük", "events.event_date oxunmayan tarixlər", 0, int(event_dates.isna().sum()))
    add("T-event-year", "vaxtında olma", "events.event_date 2026-cı ildən kənar tarixlər", 0, int((event_dates.dt.year != 2026).sum()))
    add("T-event-range", "vaxtında olma", "events.event_date aralığı", ["2026-01-01", "2026-11-28"], [str(event_dates.min().date()), str(event_dates.max().date())])
    add("T-change-date-parse", "düzgünlük", "changes.changed_at oxunmayan tarixlər", 0, int(change_dates.isna().sum()))
    add("T-change-month-start", "ardıcıllıq", "changes.changed_at ayın 1-i olmayan sətirlər", 0, int((change_dates.dt.day != 1).sum()))
    add("T-change-range", "vaxtında olma", "changes.changed_at hadisə aralığından kənar tarixlər", 0, int(((change_dates < event_dates.min()) | (change_dates > event_dates.max())).sum()))

    # --- unicode / whitespace --------------------------------------------
    text_cols = {
        "people": ["name", "branch", "plan"],
        "items": ["title", "category"],
        "events": ["branch", "event_date"],
        "changes": ["new_branch", "new_plan", "changed_at"],
    }
    nfc_bad = 0
    space_bad = 0
    for kind, cols in text_cols.items():
        for col in cols:
            for value in raw[kind][col].astype(str):
                if value != unicodedata.normalize("NFC", value):
                    nfc_bad += 1
                if value != value.strip():
                    space_bad += 1
    add("N-nfc", "ardıcıllıq", "NFC normallaşması pozulan mətn xanaları", 0, nfc_bad)
    add("N-space", "ardıcıllıq", "başında/sonunda boşluq olan mətn xanaları", 0, space_bad)

    # --- changes semantics (used by SCD2) --------------------------------
    merged = changes.merge(people, on="person_id", how="left", validate="many_to_one")
    noop_mask = (merged.new_branch == merged.branch) & (merged.new_plan == merged.plan)
    branch_change = int((merged.new_branch != merged.branch).sum())
    plan_change = int((merged.new_plan != merged.plan).sum())
    both_change = int(((merged.new_branch != merged.branch) & (merged.new_plan != merged.plan)).sum())
    add("H-noop", "düzgünlük", "changes: heç nəyi dəyişməyən (no-op) sətirlər", 3, int(noop_mask.sum()))
    add("H-effective", "düzgünlük", "changes: ən azı bir atributu dəyişən sətirlər", 42, int((~noop_mask).sum()))
    add("H-affected", "düzgünlük", "changes: dəyişikliyi olan unikal şəxslər", 42, int(changes.loc[~noop_mask.values, "person_id"].nunique()))
    add("H-branch", "düzgünlük", "changes: filialı dəyişən sətirlər", 39, branch_change)
    add("H-plan", "düzgünlük", "changes: planı dəyişən sətirlər", 17, plan_change)
    add("H-both", "düzgünlük", "changes: həm filialı, həm planı dəyişən sətirlər", 14, both_change)

    ordered = changes.assign(changed_at=change_dates).sort_values(["person_id", "changed_at"])
    out_of_order = 0
    for _, grp in ordered.groupby("person_id"):
        diffs = grp.changed_at.diff().dropna()
        if (diffs <= pd.Timedelta(0)).any():
            out_of_order += 1
    add("H-order", "ardıcıllıq", "changes: bir şəxs üçün tarix sırası pozulan hallar", 0, out_of_order)

    facts = {
        "branch_counts": {k: int(v) for k, v in events.branch.value_counts().sort_index().items()},
        "people_branch_counts": {k: int(v) for k, v in people.branch.value_counts().sort_index().items()},
        "plan_counts": {k: int(v) for k, v in people.plan.value_counts().sort_index().items()},
        "category_counts": {k: int(v) for k, v in items.category.value_counts().sort_index().items()},
        "quantity_counts": {str(int(k)): int(v) for k, v in events.quantity.value_counts().sort_index().items()},
        "event_months": {k: int(v) for k, v in event_dates.dt.strftime("%Y-%m").value_counts().sort_index().items()},
        "event_min_date": str(event_dates.min().date()),
        "event_max_date": str(event_dates.max().date()),
        "changes_min_date": str(change_dates.min().date()),
        "changes_max_date": str(change_dates.max().date()),
        "changes_noop": int(noop_mask.sum()),
        "changes_noop_person_ids": sorted(int(x) for x in changes.loc[noop_mask.values, "person_id"]),
        "changes_effective": int((~noop_mask).sum()),
        "changes_branch_only": branch_change - both_change,
        "changes_plan_only": plan_change - both_change,
        "changes_both": both_change,
        "event_branch_equals_person_branch_share": round(float(
            events.merge(people[["person_id", "branch"]], on="person_id", suffixes=("", "_person"))
            .assign(same=lambda d: d.branch == d.branch_person)["same"].mean()
        ), 4),
        "distinct_branches_per_person_in_events": {str(k): int(v) for k, v in events.groupby("person_id").branch.nunique().value_counts().sort_index().items()},
        "rows": {kind: int(len(df)) for kind, df in raw.items()},
        "columns": {kind: list(df.columns) for kind, df in raw.items()},
        "dtypes": {kind: {col: str(dtype) for col, dtype in df.dtypes.items()} for kind, df in raw.items()},
        "missing": {kind: {col: int(n) for col, n in df.isna().sum().items() if n} for kind, df in raw.items()},
    }
    return checks, facts


def format_report(raw: dict[str, pd.DataFrame], checks: list[dict], facts: dict) -> str:
    lines: list[str] = []
    lines.append("=== 1. XAM DATANIN PROFİLİ (gen_w3.py 2026201145) ===")
    lines.append("Domen: kinoteatr (tamaşaçı, film, bilet satışı)")
    lines.append(f"Filiallar: {sorted(set(raw['people'].branch))}")
    lines.append("")
    for kind, df in raw.items():
        lines.append(f"[{kind}] shape={df.shape}  sütunlar={list(df.columns)}")
        lines.append("  " + df.head(3).to_string(index=False).replace("\n", "\n  "))
    lines.append("")
    lines.append("Boş xanalar: " + str({k: int(v.isna().sum().sum()) for k, v in raw.items()}))
    lines.append("Təkrarlanan sətirlər: " + str({k: int(v.duplicated().sum()) for k, v in raw.items()}))
    lines.append("")
    lines.append("events.branch sayı: " + str(facts["branch_counts"]))
    lines.append("people.branch sayı: " + str(facts["people_branch_counts"]))
    lines.append("people.plan sayı: " + str(facts["plan_counts"]))
    lines.append("items.category sayı: " + str(facts["category_counts"]))
    lines.append("events.quantity sayı: " + str(facts["quantity_counts"]))
    lines.append("events.event_date aralığı: " + f"{facts['event_min_date']} .. {facts['event_max_date']}")
    lines.append("changes.changed_at aralığı: " + f"{facts['changes_min_date']} .. {facts['changes_max_date']}")
    lines.append(
        "changes: cəmi={rows[changes]}, real dəyişiklik={changes_effective}, no-op={changes_noop}, "
        "filial={changes_branch_only} yalnız + {changes_both} hər ikisi, plan={changes_plan_only} yalnız".format(**facts)
    )
    lines.append("no-op person_id-lər: " + str(facts["changes_noop_person_ids"]))
    lines.append(
        "events.branch == people.branch payı: {event_branch_equals_person_branch_share} "
        "(hər şəxsin hadisəsi 3 filialda da var)".format(**facts)
    )
    lines.append("")
    lines.append(f"=== YOXLAMALAR ({sum(c['passed'] for c in checks)}/{len(checks)} keçdi) ===")
    for c in checks:
        mark = "OK  " if c["passed"] else "FAIL"
        exp = c["expected"]
        act = c["actual"]
        if isinstance(exp, list) and len(exp) > 8:
            exp = f"list[{len(exp)}]"
        if isinstance(act, list) and len(act) > 8:
            act = f"list[{len(act)}]"
        lines.append(f"{mark} [{c['id']}] {c['dimension']:12s} {c['check']} | gözlənilən={exp!r} faktiki={act!r}")
    return "\n".join(lines)


def main() -> dict:
    ensure_dirs()
    generated = ensure_raw_data()
    raw = load_raw()
    checks, facts = build_checks(raw)
    report = format_report(raw, checks, facts)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "validation.txt").write_text(report + "\n", encoding="utf-8")
    (OUTPUT_DIR / "validation.json").write_text(
        json.dumps(
            {
                "generator": generated,
                "student_id": "M2026201145",
                "domain": "kinoteatr",
                "facts": facts,
                "checks": checks,
                "all_passed": all(c["passed"] for c in checks),
            },
            ensure_ascii=False,
            indent=2,
            default=_json_default,
        )
        + "\n",
        encoding="utf-8",
    )
    print(report)
    failed = [c["id"] for c in checks if not c["passed"]]
    if failed:
        raise SystemExit(f"validation checks failed: {failed}")
    return {"raw": raw, "checks": checks, "facts": facts}


if __name__ == "__main__":
    main()
