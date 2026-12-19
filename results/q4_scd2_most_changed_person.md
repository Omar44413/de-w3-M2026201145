# 4) SCD2 — ən çox dəyişikliyi olan tamaşaçının bütün versiyaları

- Mənbə: `queries/q4_scd2_most_changed_person.sql`
- changes: 45 sətir → 42 tətbiq olundu, 3 no-op buraxıldı
- dim_person: 800 → 842 sətir

| person_key | person_id | name | branch_name | plan | valid_from | valid_to | is_current | change_count | persons_with_same_change_count |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 5 | tamaşaçı_5 | Nəsimi | premium | 2026-01-01 | 2026-07-01 | False | 1 | 42 |
| 808 | 5 | tamaşaçı_5 | Nərimanov | premium | 2026-07-01 | 9999-12-31 | True | 1 | 42 |
