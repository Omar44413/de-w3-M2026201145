-- 4) SCD Tip 2: ən çox dəyişikliyi (versiyası) olan tamaşaçının bütün versiyaları.
--
-- Versiya sayı = COUNT(*) dim_person üzrə person_id üzrə; dəyişiklik sayı = versiya sayı − 1.
-- 42 nəfərin hər birində 1 dəyişiklik (2 versiya) olduğu üçün bərabərliyi
-- ən kiçik person_id həll edir (ORDER BY version_count DESC, person_id ASC LIMIT 1).
-- Nəticə: seçilmiş şəxsin bütün tarixi versiyaları [valid_from, valid_to) ilə.

WITH version_counts AS (
    SELECT person_id,
           COUNT(*) AS version_count,
           COUNT(*) - 1 AS change_count
    FROM dim_person
    GROUP BY person_id
),
top_person AS (
    SELECT person_id, version_count, change_count
    FROM version_counts
    ORDER BY version_count DESC, person_id ASC
    LIMIT 1
),
tied AS (
    SELECT COUNT(*) AS tied_persons
    FROM version_counts, top_person
    WHERE version_counts.version_count = top_person.version_count
)
SELECT p.person_key,
       p.person_id,
       p.name,
       b.branch_name,
       p.plan,
       p.valid_from,
       p.valid_to,
       p.is_current,
       t.change_count,
       (SELECT tied_persons FROM tied) AS persons_with_same_change_count
FROM dim_person AS p
JOIN top_person AS t ON t.person_id = p.person_id
JOIN dim_branch AS b ON b.branch_key = p.branch_key
ORDER BY p.valid_from, p.person_key;
