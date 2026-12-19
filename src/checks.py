"""Step 7 — end-to-end integrity checks for the warehouse and query results.

Every check compares an expected value (computed independently from the raw
CSVs in pandas or from first principles) with the actual value in DuckDB or in
``results/*.csv``.  Writes ``results/checks.json`` and ``results/checks.txt``
and exits with a non-zero code if any check fails.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from config import (
    CHANGES_CSV,
    EVENTS_CSV,
    ITEMS_CSV,
    OUTPUT_DIR,
    PEOPLE_CSV,
    SENTINEL_DATE,
)
from db import fetch_df, fetch_scalar, get_engine, table_counts

CSV = OUTPUT_DIR


class Checker:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, check_id: str, area: str, description: str, expected, actual) -> None:
        passed = expected == actual
        if isinstance(expected, (float,)) or isinstance(actual, (float,)):
            try:
                passed = abs(float(expected) - float(actual)) < 0.011
            except (TypeError, ValueError):
                passed = False
        self.items.append(
            {
                "id": check_id,
                "area": area,
                "check": description,
                "expected": expected,
                "actual": actual,
                "passed": bool(passed),
            }
        )

    def close_to(self, check_id: str, area: str, description: str, expected: float, actual: float) -> None:
        ok = abs(float(expected) - float(actual)) < 0.011
        self.items.append(
            {
                "id": check_id,
                "area": area,
                "check": description,
                "expected": expected,
                "actual": actual,
                "passed": bool(ok),
            }
        )

    def report(self) -> str:
        lines = ["=== 7. Yekun yoxlamalar (tamamlıq, SCD2, fakt, sorğu invariantları) ==="]
        current_area = None
        for item in self.items:
            if item["area"] != current_area:
                current_area = item["area"]
                lines.append("")
                lines.append(f"--- {current_area} ---")
            mark = "OK  " if item["passed"] else "FAIL"
            exp, act = item["expected"], item["actual"]
            lines.append(f"{mark} [{item['id']}] {item['check']} | gözlənilən={exp!r} faktiki={act!r}")
        passed = sum(1 for i in self.items if i["passed"])
        lines.append("")
        lines.append(f"NƏTİCƏ: {passed}/{len(self.items)} yoxlama keçdi")
        return "\n".join(lines)


def read_result(name: str) -> pd.DataFrame:
    return pd.read_csv(OUTPUT_DIR / f"{name}.csv", encoding="utf-8")


def main() -> dict:
    engine = get_engine()
    c = Checker()
    try:
        people = pd.read_csv(PEOPLE_CSV, encoding="utf-8")
        items = pd.read_csv(ITEMS_CSV, encoding="utf-8")
        events = pd.read_csv(EVENTS_CSV, encoding="utf-8")
        changes = pd.read_csv(CHANGES_CSV, encoding="utf-8")

        merged_changes = changes.merge(people, on="person_id", how="left", suffixes=("", "_orig"))
        noop_mask = (merged_changes["new_branch"] == merged_changes["branch"]) & (
            merged_changes["new_plan"] == merged_changes["plan"]
        )
        applied = changes.loc[~noop_mask.to_numpy()].sort_values(["changed_at", "person_id"])
        noops = changes.loc[noop_mask.to_numpy()]

        # ================================================================ 1. row counts
        counts = table_counts(engine)
        expected_counts = {
            "dim_date": 332,
            "dim_branch": 3,
            "dim_item": 300,
            "dim_person": 842,
            "fact_event": 25000,
        }
        for table, expected in expected_counts.items():
            c.add(f"CNT-{table}", "1. Cədvəl sətir sayları", f"{table} sətir sayı", expected, counts[table])

        # ================================================================ 2. dimensions
        date_span = fetch_df(
            engine,
            """
            SELECT MIN(full_date) AS min_d, MAX(full_date) AS max_d, COUNT(*) AS n,
                   COUNT(DISTINCT full_date) AS n_distinct,
                   SUM(CASE WHEN date_key <> CAST(strftime(full_date, '%Y%m%d') AS INTEGER) THEN 1 ELSE 0 END) AS bad_key,
                   SUM(CASE WHEN day <> CAST(EXTRACT(day FROM full_date) AS INTEGER) THEN 1 ELSE 0 END) AS bad_day
            FROM dim_date
            """,
        ).iloc[0]
        c.add("DIM-date-range", "2. Ölçülər", "dim_date min..max tarix", ["2026-01-01", "2026-11-28"], [str(date_span.min_d), str(date_span.max_d)])
        c.add("DIM-date-days", "2. Ölçülər", "dim_date gün sayı (davamlı, 2026-01-01..2026-11-28)", 332, int(date_span.n))
        c.add("DIM-date-distinct", "2. Ölçülər", "dim_date unikal full_date", 332, int(date_span.n_distinct))
        c.add("DIM-date-keyfmt", "2. Ölçülər", "date_key = YYYYMMDD formatı pozulan sətirlər", 0, int(date_span.bad_key))
        c.add("DIM-date-day", "2. Ölçülər", "dim_date.day səhv olan sətirlər", 0, int(date_span.bad_day))

        branches = sorted(fetch_df(engine, "SELECT branch_name FROM dim_branch").branch_name.tolist())
        c.add("DIM-branch-names", "2. Ölçülər", "dim_branch adları", ["Nərimanov", "Nəsimi", "Xətai"], branches)
        item_stats = fetch_df(
            engine,
            """
            SELECT COUNT(*) AS n, COUNT(DISTINCT item_id) AS n_ids, MIN(price) AS min_p, MAX(price) AS max_p,
                   SUM(CASE WHEN category NOT IN ('A','B','C','D') OR price <= 0 OR title IS NULL THEN 1 ELSE 0 END) AS bad
            FROM dim_item
            """,
        ).iloc[0]
        c.add("DIM-item-natural-key", "2. Ölçülər", "dim_item unikal item_id sayı", 300, int(item_stats.n_ids))
        c.add("DIM-item-valid", "2. Ölçülər", "dim_item kateqoriya/qiymət pozulan sətirlər", 0, int(item_stats.bad))

        # ================================================================ 3. SCD2 structure
        def scalar(sql: str, params: dict | None = None):
            return fetch_scalar(engine, sql, params)

        c.add(
            "SCD-current-one",
            "3. SCD2 (dim_person)",
            "hər person_id üçün dəqiq 1 cari versiya (is_current) olmayan şəxslər",
            0,
            int(scalar("SELECT COUNT(*) FROM (SELECT person_id FROM dim_person GROUP BY person_id HAVING SUM(CASE WHEN is_current THEN 1 ELSE 0 END) <> 1)")),
        )
        c.add("SCD-persons", "3. SCD2 (dim_person)", "dim_person üzrə unikal person_id sayı (xam 800)", 800, int(scalar("SELECT COUNT(DISTINCT person_id) FROM dim_person")))
        c.add("SCD-current-rows", "3. SCD2 (dim_person)", "cari versiyaların sayı (is_current = TRUE)", 800, int(scalar("SELECT COUNT(*) FROM dim_person WHERE is_current")))
        c.add("SCD-interval-order", "3. SCD2 (dim_person)", "valid_from < valid_to pozulan sətirlər", 0, int(scalar("SELECT COUNT(*) FROM dim_person WHERE NOT (valid_from < valid_to)")))
        c.add(
            "SCD-overlap",
            "3. SCD2 (dim_person)",
            "eyni şəxsin üst-üstə düşən versiya cütləri [valid_from, valid_to)",
            0,
            int(
                scalar(
                    "SELECT COUNT(*) FROM dim_person a JOIN dim_person b "
                    "ON a.person_id = b.person_id AND a.person_key < b.person_key "
                    "WHERE a.valid_from < b.valid_to AND b.valid_from < a.valid_to"
                )
            ),
        )
        c.add(
            "SCD-gap",
            "3. SCD2 (dim_person)",
            "eyni şəxsin ardıcıl versiyaları arasında boşluq (prev.valid_to <> next.valid_from)",
            0,
            int(
                scalar(
                    "WITH v AS (SELECT person_id, valid_from, LAG(valid_to) OVER (PARTITION BY person_id ORDER BY valid_from) AS prev_to FROM dim_person) "
                    "SELECT COUNT(*) FROM v WHERE prev_to IS NOT NULL AND prev_to <> valid_from"
                )
            ),
        )
        c.add("SCD-first-from", "3. SCD2 (dim_person)", "ilk versiyası 2026-01-01-dən başlamayan şəxslər", 0, int(scalar("SELECT COUNT(DISTINCT person_id) FROM dim_person WHERE valid_from < DATE '2026-01-01'")))
        c.add("SCD-first-rows", "3. SCD2 (dim_person)", "valid_from = 2026-01-01 olan ilk versiya sətirləri", 800, int(scalar("SELECT COUNT(*) FROM dim_person WHERE valid_from = DATE '2026-01-01'")))
        c.add(
            "SCD-sentinel",
            "3. SCD2 (dim_person)",
            "is_current ↔ valid_to = 9999-12-31 uyğunsuzluğu",
            0,
            int(scalar(f"SELECT COUNT(*) FROM dim_person WHERE (is_current AND valid_to <> DATE '{SENTINEL_DATE}') OR (NOT is_current AND valid_to = DATE '{SENTINEL_DATE}')")),
        )
        c.add("SCD-open-max", "3. SCD2 (dim_person)", "cari versiyanın valid_to dəyəri 9999-12-31 olan sətirlər", 800, int(scalar(f"SELECT COUNT(*) FROM dim_person WHERE is_current AND valid_to = DATE '{SENTINEL_DATE}'")))

        version_dist = fetch_df(engine, "SELECT c AS versions, COUNT(*) AS persons FROM (SELECT person_id, COUNT(*) AS c FROM dim_person GROUP BY person_id) GROUP BY c ORDER BY c")
        dist_dict = {int(r.versions): int(r.persons) for r in version_dist.itertuples(index=False)}
        c.add("SCD-versions-dist", "3. SCD2 (dim_person)", "versiya sayı bölgüsü {1: 758, 2: 42}", {1: 758, 2: 42}, dist_dict)
        c.add("SCD-total-added", "3. SCD2 (dim_person)", "xam people 800 + tətbiq olunan dəyişiklik 42 = 842", 842, counts["dim_person"])
        c.add("SCD-changes-noop", "3. SCD2 (dim_person)", "no-op dəyişiklik sayı (xam faylda)", 3, int(len(noops)))
        c.add("SCD-changes-applied", "3. SCD2 (dim_person)", "real dəyişiklik sayı (xam faylda)", 42, int(len(applied)))

        # initial versions == raw people
        init = fetch_df(
            engine,
            """
            SELECT p.person_id, p.name, b.branch_name AS branch, p.plan
            FROM dim_person AS p JOIN dim_branch AS b ON b.branch_key = p.branch_key
            WHERE p.valid_from = DATE '2026-01-01'
            ORDER BY p.person_id
            """,
        )
        init_cmp = people.merge(init, on="person_id", how="outer", suffixes=("_raw", "_db"), indicator=True)
        init_bad = int(
            (
                (init_cmp["_merge"] != "both")
                | (init_cmp["name_raw"] != init_cmp["name_db"])
                | (init_cmp["branch_raw"] != init_cmp["branch_db"])
                | (init_cmp["plan_raw"] != init_cmp["plan_db"])
            ).sum()
        )
        c.add("SCD-initial-eq-raw", "3. SCD2 (dim_person)", "2026-01-01 ilk versiyalar xam people ilə eynidir (uyğunsuz sətir)", 0, init_bad)

        # current state == raw people + all effective changes in chronological order
        expected_state = people.set_index("person_id")[["branch", "plan"]].copy()
        for change in applied.itertuples(index=False):
            expected_state.loc[int(change.person_id), ["branch", "plan"]] = [change.new_branch, change.new_plan]
        expected_state = expected_state.reset_index()
        current = fetch_df(
            engine,
            """
            SELECT p.person_id, b.branch_name AS branch, p.plan
            FROM dim_person AS p JOIN dim_branch AS b ON b.branch_key = p.branch_key
            WHERE p.is_current
            ORDER BY p.person_id
            """,
        )
        cur_cmp = expected_state.merge(current, on="person_id", how="outer", suffixes=("_exp", "_db"), indicator=True)
        cur_bad = int(
            ((cur_cmp["_merge"] != "both") | (cur_cmp["branch_exp"] != cur_cmp["branch_db"]) | (cur_cmp["plan_exp"] != cur_cmp["plan_db"])).sum()
        )
        c.add("SCD-current-eq-expected", "3. SCD2 (dim_person)", "cari vəziyyət = xam people + 42 real dəyişiklik (uyğunsuz şəxs)", 0, cur_bad)

        # each effective change produced a version matching new_branch/new_plan at changed_at
        versions = fetch_df(
            engine,
            """
            SELECT p.person_id, p.valid_from, b.branch_name AS branch, p.plan, p.is_current
            FROM dim_person AS p JOIN dim_branch AS b ON b.branch_key = p.branch_key
            WHERE p.valid_from > DATE '2026-01-01'
            ORDER BY p.person_id
            """,
        )
        expected_versions = pd.DataFrame(
            {
                "person_id": applied["person_id"].astype(int).tolist(),
                "valid_from": pd.to_datetime(applied["changed_at"]).dt.date.tolist(),
                "branch": applied["new_branch"].tolist(),
                "plan": applied["new_plan"].tolist(),
            }
        ).sort_values("person_id").reset_index(drop=True)
        actual_versions = versions.assign(valid_from=pd.to_datetime(versions["valid_from"]).dt.date).sort_values("person_id").reset_index(drop=True)
        versions_match = expected_versions.equals(actual_versions[["person_id", "valid_from", "branch", "plan"]])
        c.add("SCD-versions-eq-changes", "3. SCD2 (dim_person)", "valid_from > 2026-01-01 olan 42 versiya = 42 real dəyişiklik (person_id, tarix, filial, plan)", True, bool(versions_match))
        c.add("SCD-changed-versions-closed-old", "3. SCD2 (dim_person)", "dəyişmiş şəxslərin köhnə versiyaları is_current = FALSE", 42, int(scalar("SELECT COUNT(*) FROM dim_person WHERE valid_from = DATE '2026-01-01' AND NOT is_current")))
        noop_versions = 0
        for row in noops.itertuples(index=False):
            noop_versions += int(
                scalar(
                    "SELECT COUNT(*) FROM dim_person WHERE person_id = :pid AND valid_from = CAST(:d AS DATE)",
                    {"pid": int(row.person_id), "d": str(row.changed_at)},
                )
            )
        c.add("SCD-noop-no-version", "3. SCD2 (dim_person)", "no-op dəyişikliklər üçün yaradılmış versiya sayı (olmamalıdır)", 0, noop_versions)

        # ================================================================ 4. facts
        exp = events.merge(items[["item_id", "price"]], on="item_id", how="left", validate="many_to_one")
        expected_revenue = round(float((exp["price"] * exp["quantity"]).sum()), 2)
        expected_tickets = int(exp["quantity"].sum())
        fact = fetch_df(
            engine,
            """
            SELECT COUNT(*) AS n, COUNT(DISTINCT event_id) AS n_ids, SUM(quantity) AS tickets,
                   ROUND(SUM(revenue), 2) AS revenue, MIN(date_key) AS min_dk, MAX(date_key) AS max_dk,
                   COUNT(DISTINCT person_key) AS n_person_versions, COUNT(DISTINCT item_key) AS n_items,
                   COUNT(DISTINCT branch_key) AS n_branches
            FROM fact_event
            """,
        ).iloc[0]
        c.add("FACT-events", "4. Fakt (fact_event)", "fact_event sətir sayı", 25000, int(fact.n))
        c.add("FACT-event-ids", "4. Fakt (fact_event)", "unikal event_id sayı", 25000, int(fact.n_ids))
        c.add("FACT-tickets", "4. Fakt (fact_event)", "SUM(quantity) xam CSV ilə", expected_tickets, int(fact.tickets))
        c.close_to("FACT-revenue", "4. Fakt (fact_event)", "SUM(revenue) xam CSV-dən pandas hesabı ilə", expected_revenue, float(fact.revenue))
        c.add("FACT-date-range", "4. Fakt (fact_event)", "fact date_key aralığı", [20260101, 20261128], [int(fact.min_dk), int(fact.max_dk)])
        c.add("FACT-items-used", "4. Fakt (fact_event)", "faktda istifadə olunan unikal film sayı", 300, int(fact.n_items))
        c.add("FACT-branches-used", "4. Fakt (fact_event)", "faktda istifadə olunan filial sayı", 3, int(fact.n_branches))

        c.add("FACT-fk-orphans", "4. Fakt (fact_event)", "yetim açar (FK) olan fakt sətirləri", 0, int(scalar("SELECT COUNT(*) FROM fact_event f LEFT JOIN dim_date d ON d.date_key=f.date_key LEFT JOIN dim_item i ON i.item_key=f.item_key LEFT JOIN dim_branch b ON b.branch_key=f.branch_key LEFT JOIN dim_person p ON p.person_key=f.person_key WHERE d.date_key IS NULL OR i.item_key IS NULL OR b.branch_key IS NULL OR p.person_key IS NULL")))
        c.add(
            "FACT-point-in-time",
            "4. Fakt (fact_event)",
            "hadisə tarixi şəxsin versiya aralığından [valid_from, valid_to) kənardadır",
            0,
            int(scalar("SELECT COUNT(*) FROM fact_event f JOIN dim_person p ON p.person_key=f.person_key JOIN dim_date d ON d.date_key=f.date_key WHERE NOT (d.full_date >= p.valid_from AND d.full_date < p.valid_to)")),
        )
        c.add(
            "FACT-price-revenue",
            "4. Fakt (fact_event)",
            "unit_price <> dim_item.price və ya revenue <> quantity × price olan sətirlər",
            0,
            int(scalar("SELECT COUNT(*) FROM fact_event f JOIN dim_item i ON i.item_key=f.item_key WHERE f.unit_price <> i.price OR f.revenue <> f.quantity * i.price")),
        )
        c.add(
            "FACT-exactly-one-version",
            "4. Fakt (fact_event)",
            "hər hadisənin tarixində şəxsin dəqiq 1 uyğun versiyası olmayan hadisələr",
            0,
            int(
                scalar(
                    """
                    SELECT COUNT(*) FROM (
                        SELECT f.event_id
                        FROM fact_event f
                        JOIN dim_person v ON v.person_key = f.person_key
                        JOIN dim_date d ON d.date_key = f.date_key
                        LEFT JOIN dim_person p2 ON p2.person_id = v.person_id
                             AND d.full_date >= p2.valid_from AND d.full_date < p2.valid_to
                        GROUP BY f.event_id
                        HAVING COUNT(p2.person_key) <> 1
                    )
                    """
                )
            ),
        )

        # branch of fact vs raw events (fact branch = sale branch)
        db_branch_counts = dict(
            fetch_df(
                engine,
                "SELECT b.branch_name, COUNT(*) AS n FROM fact_event f JOIN dim_branch b ON b.branch_key=f.branch_key GROUP BY 1 ORDER BY 1",
            ).itertuples(index=False, name=None)
        )
        raw_branch_counts = {k: int(v) for k, v in events.branch.value_counts().sort_index().items()}
        c.add("FACT-branch-counts", "4. Fakt (fact_event)", "filial üzrə hadisə sayı xam CSV ilə", raw_branch_counts, {k: int(v) for k, v in db_branch_counts.items()})

        # point-in-time historical attribution for changed persons
        changed_events = events.merge(applied[["person_id", "changed_at"]], on="person_id", how="inner")
        exp_before = int((changed_events["event_date"] < changed_events["changed_at"]).sum())
        exp_after = int((changed_events["event_date"] >= changed_events["changed_at"]).sum())
        db_versions_usage = fetch_df(
            engine,
            """
            SELECT CASE WHEN p.valid_from = DATE '2026-01-01' THEN 'initial' ELSE 'changed' END AS kind,
                   p.is_current, COUNT(*) AS events
            FROM fact_event f JOIN dim_person p ON p.person_key = f.person_key
            GROUP BY 1, 2 ORDER BY 1, 2
            """,
        )
        usage = {(str(r.kind), bool(r.is_current)): int(r.events) for r in db_versions_usage.itertuples(index=False)}
        c.add("FACT-changed-before", "4. Fakt (fact_event)", "dəyişmiş şəxslərin dəyişiklikdən ƏVVƏLKİ hadisələri (ilk versiya, bağlanmış) xam CSV ilə", exp_before, usage.get(("initial", False), 0))
        c.add("FACT-changed-after", "4. Fakt (fact_event)", "dəyişmiş şəxslərin dəyişiklikdən SONRAKI hadisələri (yeni cari versiya) xam CSV ilə", exp_after, usage.get(("changed", True), 0))
        c.add("FACT-unchanged-current", "4. Fakt (fact_event)", "dəyişməmiş şəxslərin hadisələri (ilk = cari versiya)", 25000 - exp_before - exp_after, usage.get(("initial", True), 0))

        # ================================================================ 5. query invariants
        total_revenue = expected_revenue
        total_events = 25000

        q5a = read_result("q5a_branch_monthly")
        c.add("Q5A-rows", "5. Sorğu nəticələri (invariantlar)", "5a sətir sayı = 11 ay × 3 filial", 33, int(len(q5a)))
        c.add("Q5A-events", "5. Sorğu nəticələri (invariantlar)", "5a cəm events = 25 000", total_events, int(q5a["events"].sum()))
        c.close_to("Q5A-revenue", "5. Sorğu nəticələri (invariantlar)", "5a cəm revenue = fakt cəmi", total_revenue, round(float(q5a["revenue"].sum()), 2))
        c.add("Q5A-months", "5. Sorğu nəticələri (invariantlar)", "5a aylar 1..11, hər ay 3 filial", {m: 3 for m in range(1, 12)}, {int(m): int(v) for m, v in q5a.groupby("month").size().items()})
        db_monthly = fetch_df(
            engine,
            "SELECT d.month, COUNT(*) AS events, ROUND(SUM(f.revenue), 2) AS revenue FROM fact_event f JOIN dim_date d ON d.date_key=f.date_key GROUP BY 1 ORDER BY 1",
        )
        a_monthly = q5a.groupby("month", as_index=False).agg(events=("events", "sum"), revenue=("revenue", "sum")).round(2)
        db_rows = [(int(r.month), int(r.events), round(float(r.revenue), 2)) for r in db_monthly.itertuples(index=False)]
        a_rows = [(int(r.month), int(r.events), round(float(r.revenue), 2)) for r in a_monthly.itertuples(index=False)]
        c.add("Q5A-matches-fact", "5. Sorğu nəticələri (invariantlar)", "5a aylıq cəmlər birbaşa fakt aqreqasiyası ilə eynidir", True, db_rows == a_rows)

        q5b = read_result("q5b_top3_items_monthly")
        q5b_rank = read_result("q5b_rank_alternative")
        c.add("Q5B-rows", "5. Sorğu nəticələri (invariantlar)", "5b sətir sayı = 11 ay × 3", 33, int(len(q5b)))
        c.add("Q5B-three-per-month", "5. Sorğu nəticələri (invariantlar)", "5b hər ayda DENSE_RANK dəyərləri [1, 2, 3]", {m: [1, 2, 3] for m in range(1, 12)}, {int(m): sorted(int(x) for x in g.revenue_rank) for m, g in q5b.groupby("month")})
        # independent top-3 per month from fact table
        all_monthly = fetch_df(
            engine,
            """
            SELECT d.month, i.item_id, i.title, i.category, COUNT(*) AS events, SUM(f.quantity) AS tickets,
                   CAST(ROUND(SUM(f.revenue), 2) AS DECIMAL(14, 2)) AS revenue
            FROM fact_event f JOIN dim_date d ON d.date_key=f.date_key JOIN dim_item i ON i.item_key=f.item_key
            WHERE d.year = 2026
            GROUP BY d.month, i.item_id, i.title, i.category
            """,
        )
        expected_top = (
            all_monthly.sort_values(["month", "revenue", "item_id"], ascending=[True, False, True])
            .groupby("month", group_keys=False)
            .head(3)
            .sort_values(["month", "revenue", "item_id"], ascending=[True, False, True])
            .reset_index(drop=True)
        )
        actual_top = q5b.sort_values(["month", "revenue", "item_id"], ascending=[True, False, True]).reset_index(drop=True)
        same_top = expected_top[["month", "item_id", "title", "events", "tickets"]].astype({"month": int, "item_id": int, "events": int, "tickets": int}).equals(
            actual_top[["month", "item_id", "title", "events", "tickets"]].astype({"month": int, "item_id": int, "events": int, "tickets": int})
        ) and (expected_top["revenue"].astype(float).round(2).tolist() == actual_top["revenue"].astype(float).round(2).tolist())
        c.add("Q5B-top3-correct", "5. Sorğu nəticələri (invariantlar)", "5b hər ayın top-3 filmi birbaşa fakt sıralaması ilə eynidir (rank düzgün)", True, bool(same_top))
        c.add("Q5B-rank-alt-identical", "5. Sorğu nəticələri (invariantlar)", "RANK variantı DENSE_RANK nəticəsi ilə eynidir (bu datada sərhəddə bərabərlik yoxdur)", True, bool(q5b[["month", "item_id", "revenue"]].reset_index(drop=True).equals(q5b_rank[["month", "item_id", "revenue"]].reset_index(drop=True))))

        q5c = read_result("q5c_branch_monthly_growth")
        c.add("Q5C-rows", "5. Sorğu nəticələri (invariantlar)", "5c sətir sayı = 33", 33, int(len(q5c)))
        null_growth = q5c[q5c["growth_pct"].isna()]
        c.add("Q5C-first-month-null", "5. Sorğu nəticələri (invariantlar)", "5c ilk ay (yanvar) growth_pct NULL olan sətirlər (hər filial üçün 1)", 3, int(len(null_growth)))
        c.add("Q5C-first-month-ok", "5. Sorğu nəticələri (invariantlar)", "5c NULL growth_pct yalnız month = 1 sətirlərindədir", True, bool((null_growth["month"] == 1).all() and len(null_growth) == 3))
        merged_c = q5c.merge(q5a.rename(columns={"revenue": "rev_a", "events": "ev_a"}), on=["year", "month", "branch_name"], how="left")
        recomputed = (100.0 * (merged_c["revenue"] - merged_c["prev_revenue"]) / merged_c["prev_revenue"]).round(2)
        nonnull = merged_c["growth_pct"].notna()
        max_delta = float((recomputed[nonnull] - merged_c.loc[nonnull, "growth_pct"].astype(float)).abs().max())
        c.add("Q5C-formula", "5. Sorğu nəticələri (invariantlar)", "5c growth_pct = 100 × (revenue − prev_revenue) / prev_revenue (max fərq < 0.011)", True, bool(max_delta < 0.011))
        c.add("Q5C-prev-revenue-matches", "5. Sorğu nəticələri (invariantlar)", "5c cari ayın revenue dəyəri 5a ilə eynidir", True, bool((merged_c["revenue"] - merged_c["rev_a"]).abs().max() < 0.011))

        q5d = read_result("q5d_unused_items")
        q5d_since = read_result("q5d_unused_items_since")
        used_items = set(int(x) for x in fetch_df(engine, "SELECT DISTINCT item_key FROM fact_event").item_key)
        c.add("Q5D-alltime-rows", "5. Sorğu nəticələri (invariantlar)", "5d heç vaxt istifadə olunmamış film sayı (300 filmdən hamısı satılıb)", 300 - len(used_items), int(len(q5d)))
        c.add("Q5D-alltime-zero", "5. Sorğu nəticələri (invariantlar)", "5d nəticə xam fakt ilə eynidir (0 sətir)", 0, int(len(q5d)))
        used_since = set(
            int(x)
            for x in fetch_df(
                engine,
                "SELECT DISTINCT f.item_key FROM fact_event f JOIN dim_date d ON d.date_key=f.date_key WHERE d.full_date >= DATE '2026-11-15'",
            ).item_key
        )
        all_item_keys = set(int(x) for x in fetch_df(engine, "SELECT item_key FROM dim_item").item_key)
        expected_unused_since = sorted(all_item_keys - used_since)
        actual_unused_since = sorted(int(x) for x in q5d_since.item_key)
        c.add("Q5D-since-correct", "5. Sorğu nəticələri (invariantlar)", "5d :since=2026-11-15 pəncərəsində satılmayan filmlər (item_key siyahısı)", expected_unused_since, actual_unused_since)
        c.add("Q5D-since-count", "5. Sorğu nəticələri (invariantlar)", "5d :since pəncərəsində istifadə olunmamış film sayı", len(expected_unused_since), int(len(q5d_since)))

        q5e = read_result("q5e_scd2_vs_scd1_branch_revenue")
        c.add("Q5E-rows", "5. Sorğu nəticələri (invariantlar)", "5e sətir sayı = 3 filial", 3, int(len(q5e)))
        c.add("Q5E-events-equal", "5. Sorğu nəticələri (invariantlar)", "5e SCD2 və SCD1 üzrə cəm hadisə sayı bərabər və 25 000", [total_events, total_events], [int(q5e["events_scd2"].sum()), int(q5e["events_scd1"].sum())])
        c.close_to("Q5E-revenue-scd2", "5. Sorğu nəticələri (invariantlar)", "5e SCD2 üzrə cəm gəlir = fakt cəmi", total_revenue, round(float(q5e["revenue_scd2"].sum()), 2))
        c.close_to("Q5E-revenue-scd1", "5. Sorğu nəticələri (invariantlar)", "5e SCD1 üzrə cəm gəlir = fakt cəmi", total_revenue, round(float(q5e["revenue_scd1"].sum()), 2))
        c.close_to("Q5E-diff-sums-zero", "5. Sorğu nəticələri (invariantlar)", "5e filiallar üzrə fərqlərin cəmi = 0", 0.0, round(float(q5e["revenue_diff_scd2_minus_scd1"].sum()), 2))
        c.add("Q5E-diff-nonzero-branches", "5. Sorğu nəticələri (invariantlar)", "5e gəlir fərqi sıfırdan fərqli olan filial sayı (dəyişikliklər təsir edir)", 3, int((q5e["revenue_diff_scd2_minus_scd1"].abs() > 0.005).sum()))
        diff_ok = bool(((q5e["revenue_scd2"] - q5e["revenue_scd1"]).round(2) == q5e["revenue_diff_scd2_minus_scd1"].round(2)).all())
        c.add("Q5E-diff-formula", "5. Sorğu nəticələri (invariantlar)", "5e revenue_diff = revenue_scd2 − revenue_scd1", True, diff_ok)

        q4 = read_result("q4_scd2_most_changed_person")
        max_versions = int(scalar("SELECT MAX(c) FROM (SELECT COUNT(*) AS c FROM dim_person GROUP BY person_id)"))
        c.add("Q4-versions", "5. Sorğu nəticələri (invariantlar)", "q4 ən çox dəyişən şəxsin bütün versiyaları (2 sətir)", max_versions, int(len(q4)))
        c.add("Q4-person", "5. Sorğu nəticələri (invariantlar)", "q4 tie-break: 2 versiyalı şəxslərin ən kiçik person_id-si", int(scalar("SELECT MIN(person_id) FROM (SELECT person_id FROM dim_person GROUP BY person_id HAVING COUNT(*) = 2)")), int(q4["person_id"].iloc[0]))
        c.add("Q4-one-current", "5. Sorğu nəticələri (invariantlar)", "q4 sətirlərində cari versiya sayı", 1, int(q4["is_current"].sum()))
        intervals_ok = bool(str(q4["valid_to"].iloc[0]) == str(q4["valid_from"].iloc[1]) and str(q4["valid_to"].iloc[1]) == SENTINEL_DATE)
        c.add("Q4-contiguous", "5. Sorğu nəticələri (invariantlar)", "q4 versiyaları kəsilməzdir: [valid_from1, valid_to1) → [valid_to1=valid_from2, 9999-12-31)", True, intervals_ok)

        # ================================================================ 6. artefacts
        for name in ("injection.json", "explain_index.json", "scd2.json", "fact_load.json", "load_dims.json", "validation.json", "query_timings.json"):
            c.add(f"ART-{name}", "6. Artefaktlar", f"results/{name} mövcuddur", True, (OUTPUT_DIR / name).exists())
        inj = json.loads((OUTPUT_DIR / "injection.json").read_text(encoding="utf-8"))
        c.add("ART-injection-attacks", "6. Artefaktlar", "injection: bütün hücumlar unsafe-da işləyir, safe-da bloklanır", [5, 5, 5], [inj["summary"]["attacks_total"], inj["summary"]["attacks_worked_on_unsafe"], inj["summary"]["attacks_blocked_by_safe"]])
        c.add("ART-injection-testdb-deleted", "6. Artefaktlar", "injection: müvəqqəti test bazası silinib", True, bool(inj["summary"]["test_db_deleted"]))
        exp = json.loads((OUTPUT_DIR / "explain_index.json").read_text(encoding="utf-8"))
        recorded = json.loads((OUTPUT_DIR / "query_timings.json").read_text(encoding="utf-8"))
        canonical = [q for q in recorded["queries"] if q["name"] != "q5b_rank_alternative"]
        slowest_as_recorded = max(canonical, key=lambda item: item["median_seconds"])["name"]
        c.add("ART-explain-slowest", "6. Artefaktlar", "explain_index: seçilmiş sorğu deliverable q5 sorğuları arasında ən yüksək medianlı sorğudur", slowest_as_recorded, exp["slowest_query"]["name"])
        c.add("ART-explain-files", "6. Artefaktlar", "explain_index: explain_before.txt və explain_after.txt mövcuddur", True, all((OUTPUT_DIR / p).exists() for p in ("explain_before.txt", "explain_after.txt")))
    finally:
        engine.dispose()

    report = c.report()
    (OUTPUT_DIR / "checks.txt").write_text(report + "\n", encoding="utf-8")
    failed = [i["id"] for i in c.items if not i["passed"]]
    summary = {
        "student_id": "M2026201145",
        "total": len(c.items),
        "passed": len(c.items) - len(failed),
        "failed": failed,
        "all_passed": not failed,
        "checks": c.items,
    }
    (OUTPUT_DIR / "checks.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    print(report)
    if failed:
        raise SystemExit(f"integrity checks failed: {failed}")
    return summary


if __name__ == "__main__":
    main()
