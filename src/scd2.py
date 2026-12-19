"""Step 3b — apply ``changes`` to ``dim_person`` as Slowly Changing Dimension Type 2.

Rules
-----
* Changes are processed in ``(changed_at, person_id)`` order.
* A change where ``new_branch`` and ``new_plan`` already equal the current
  version is a no-op and is skipped (it must not create a fake history row).
* Otherwise:
    - if the change date equals the current version's ``valid_from`` the
      current row is corrected in place (one version per person per day);
    - else the current row is closed: ``valid_to = changed_at``,
      ``is_current = FALSE`` and a new open version is inserted:
      ``valid_from = changed_at``, ``valid_to = 9999-12-31``, ``is_current = TRUE``.
* Versions are half-open intervals ``[valid_from, valid_to)``.
"""

from __future__ import annotations

import json
import time

import pandas as pd
from sqlalchemy import Engine, text

from config import CHANGES_CSV, SENTINEL_DATE
from db import fetch_df, get_engine, read_query, table_counts
from outputs import save_frames, write_json, write_markdown

SELECT_CURRENT = text(
    """
    SELECT p.person_key, p.person_id, p.name, p.branch_key, b.branch_name,
           p.plan, p.valid_from
    FROM dim_person AS p
    JOIN dim_branch AS b ON b.branch_key = p.branch_key
    WHERE p.person_id = :person_id AND p.is_current
    """
)
SELECT_BRANCH_KEY = text("SELECT branch_key FROM dim_branch WHERE branch_name = :branch_name")
CLOSE_VERSION = text(
    """
    UPDATE dim_person
    SET valid_to = CAST(:valid_to AS DATE), is_current = FALSE
    WHERE person_key = :person_key
    """
)
UPDATE_IN_PLACE = text(
    """
    UPDATE dim_person
    SET branch_key = :branch_key, plan = :plan
    WHERE person_key = :person_key
    """
)
INSERT_VERSION = text(
    """
    INSERT INTO dim_person (person_id, name, branch_key, plan, valid_from, valid_to, is_current)
    VALUES (:person_id, :name, :branch_key, :plan,
            CAST(:valid_from AS DATE), CAST(:valid_to AS DATE), TRUE)
    """
)


def apply_changes(engine: Engine, changes: pd.DataFrame) -> dict:
    ordered = changes.assign(changed_at=pd.to_datetime(changes["changed_at"], format="%Y-%m-%d"))
    ordered = ordered.sort_values(["changed_at", "person_id"]).reset_index(drop=True)

    events: list[dict] = []
    with engine.begin() as conn:
        for row in ordered.itertuples(index=False):
            person_id = int(row.person_id)
            changed_at = row.changed_at.strftime("%Y-%m-%d")
            new_branch = str(row.new_branch)
            new_plan = str(row.new_plan)

            cur = conn.execute(SELECT_CURRENT, {"person_id": person_id}).mappings().one()
            valid_from = str(cur["valid_from"])

            if new_branch == cur["branch_name"] and new_plan == cur["plan"]:
                events.append(
                    {
                        "person_id": person_id,
                        "changed_at": changed_at,
                        "action": "noop_skipped",
                        "old_branch": cur["branch_name"],
                        "new_branch": new_branch,
                        "old_plan": cur["plan"],
                        "new_plan": new_plan,
                        "version_from": valid_from,
                    }
                )
                continue

            new_branch_key = int(
                conn.execute(SELECT_BRANCH_KEY, {"branch_name": new_branch}).scalar_one()
            )
            if changed_at == valid_from:
                conn.execute(
                    UPDATE_IN_PLACE,
                    {"branch_key": new_branch_key, "plan": new_plan, "person_key": cur["person_key"]},
                )
                action = "updated_in_place_same_day"
            else:
                conn.execute(
                    CLOSE_VERSION, {"valid_to": changed_at, "person_key": cur["person_key"]}
                )
                conn.execute(
                    INSERT_VERSION,
                    {
                        "person_id": person_id,
                        "name": cur["name"],
                        "branch_key": new_branch_key,
                        "plan": new_plan,
                        "valid_from": changed_at,
                        "valid_to": SENTINEL_DATE,
                    },
                )
                action = "closed_and_inserted"

            events.append(
                {
                    "person_id": person_id,
                    "changed_at": changed_at,
                    "action": action,
                    "old_branch": cur["branch_name"],
                    "new_branch": new_branch,
                    "old_plan": cur["plan"],
                    "new_plan": new_plan,
                    "version_from": valid_from,
                }
            )
    return {"events": events}


def main() -> dict:
    t0 = time.perf_counter()
    changes = pd.read_csv(CHANGES_CSV, encoding="utf-8")
    engine = get_engine()
    try:
        before = table_counts(engine)
        t_apply = time.perf_counter()
        result = apply_changes(engine, changes)
        apply_seconds = round(time.perf_counter() - t_apply, 4)
        after = table_counts(engine)

        versions_df = fetch_df(
            engine,
            """
            SELECT person_id, COUNT(*) AS versions,
                   MIN(valid_from) AS first_valid_from,
                   MAX(valid_to) AS last_valid_to
            FROM dim_person
            GROUP BY person_id
            ORDER BY versions DESC, person_id
            """,
        )
        q4_sql = read_query("q4_scd2_most_changed_person")
        q4_df = fetch_df(engine, q4_sql)
    finally:
        engine.dispose()

    events = result["events"]
    applied = [e for e in events if e["action"] != "noop_skipped"]
    noops = [e for e in events if e["action"] == "noop_skipped"]
    stats = {
        "student_id": "M2026201145",
        "changes_rows": int(len(changes)),
        "applied_changes": len(applied),
        "noop_skipped": len(noops),
        "noop_person_ids": [e["person_id"] for e in noops],
        "closed_and_inserted": sum(1 for e in applied if e["action"] == "closed_and_inserted"),
        "updated_in_place_same_day": sum(1 for e in applied if e["action"] == "updated_in_place_same_day"),
        "dim_person_before": before["dim_person"],
        "dim_person_after": after["dim_person"],
        "persons_total": int(versions_df.shape[0]),
        "persons_with_1_version": int((versions_df["versions"] == 1).sum()) if len(versions_df) else 0,
        "persons_with_2_versions": int((versions_df["versions"] == 2).sum()) if len(versions_df) else 0,
        "persons_with_3plus_versions": int((versions_df["versions"] >= 3).sum()) if len(versions_df) else 0,
        "max_versions": int(versions_df["versions"].max()) if len(versions_df) else 0,
        "persons_at_max_versions": int((versions_df["versions"] == versions_df["versions"].max()).sum()) if len(versions_df) else 0,
        "q4_person_id": int(q4_df["person_id"].iloc[0]),
        "q4_versions": int(len(q4_df)),
        "apply_seconds": apply_seconds,
        "total_seconds": round(time.perf_counter() - t0, 4),
        "events": events,
    }
    write_json("scd2", stats)
    save_frames("q4_scd2_most_changed_person", {"main": q4_df})
    write_markdown(
        "q4_scd2_most_changed_person",
        "4) SCD2 — ən çox dəyişikliyi olan tamaşaçının bütün versiyaları",
        q4_df,
        meta=[
            "Mənbə: `queries/q4_scd2_most_changed_person.sql`",
            f"changes: {stats['changes_rows']} sətir → {stats['applied_changes']} tətbiq olundu, {stats['noop_skipped']} no-op buraxıldı",
            f"dim_person: {stats['dim_person_before']} → {stats['dim_person_after']} sətir",
        ],
    )

    print("=== 3b. SCD Tip 2 — dim_person ===")
    print(f"changes sətirləri: {stats['changes_rows']}")
    print(f"  tətbiq olunan real dəyişiklik: {stats['applied_changes']} (closed+inserted={stats['closed_and_inserted']}, same-day update={stats['updated_in_place_same_day']})")
    print(f"  no-op (heç nə dəyişməyən, buraxıldı): {stats['noop_skipped']} → person_id {stats['noop_person_ids']}")
    print(f"dim_person: {stats['dim_person_before']} → {stats['dim_person_after']} sətir")
    print(f"1 versiyalı: {stats['persons_with_1_version']}, 2 versiyalı: {stats['persons_with_2_versions']}, 3+ versiyalı: {stats['persons_with_3plus_versions']}")
    print(f"maaş: {stats['max_versions']} versiya, bu maksimuma çatan şəxs sayı: {stats['persons_at_max_versions']}")
    print(f"SCD2 tətbiqi: {stats['apply_seconds']} s")
    print()
    print("q4 nəticəsi (ən çox dəyişən şəxs, ən kiçik person_id tie-break):")
    print(q4_df.to_string(index=False))
    return stats


if __name__ == "__main__":
    main()
