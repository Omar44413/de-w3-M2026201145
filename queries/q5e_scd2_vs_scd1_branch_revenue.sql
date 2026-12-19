-- 5(e) Filiallar üzrə gəlir: SCD Tip 2 (tarixi versiya) vs SCD Tip 1 (cari versiya).
--
-- SCD2 yanaşması: fact_event.person_key artıq hadisə tarixində etibarlı olan
-- dim_person versiyasına işarə edir; həmin versiyanın branch_key-i (tamaşaçının
-- həmin tarixdəki yaşayış filialı) götürülür.
-- SCD1 yanaşması: neçə filial dəyişdiyindən asılı olmayaraq bütün keçmiş satışlar
-- tamaşaçının BUGÜNKÜ (is_current) filialına yazılır.
-- Fərq yalnız filialı sonradan dəyişmiş tamaşaçıların köhnə filialdakı
-- satışlarından yaranır; ümumi cəm dəyişməz qalır.

WITH scd2 AS (
    SELECT b.branch_name,
           COUNT(*) AS events,
           SUM(f.revenue) AS revenue
    FROM fact_event AS f
    JOIN dim_person AS p ON p.person_key = f.person_key
    JOIN dim_branch AS b ON b.branch_key = p.branch_key
    GROUP BY b.branch_name
),
scd1 AS (
    SELECT b.branch_name,
           COUNT(*) AS events,
           SUM(f.revenue) AS revenue
    FROM fact_event AS f
    JOIN dim_person AS version ON version.person_key = f.person_key
    JOIN dim_person AS current ON current.person_id = version.person_id
                               AND current.is_current
    JOIN dim_branch AS b ON b.branch_key = current.branch_key
    GROUP BY b.branch_name
),
joined AS (
    SELECT COALESCE(s2.branch_name, s1.branch_name) AS branch_name,
           s2.events AS events_scd2,
           s2.revenue AS revenue_scd2,
           s1.events AS events_scd1,
           s1.revenue AS revenue_scd1
    FROM scd2 AS s2
    FULL OUTER JOIN scd1 AS s1 ON s1.branch_name = s2.branch_name
)
SELECT branch_name,
       events_scd2,
       CAST(ROUND(revenue_scd2, 2) AS DECIMAL(14, 2)) AS revenue_scd2,
       events_scd1,
       CAST(ROUND(revenue_scd1, 2) AS DECIMAL(14, 2)) AS revenue_scd1,
       events_scd2 - events_scd1 AS events_diff,
       CAST(ROUND(revenue_scd2 - revenue_scd1, 2) AS DECIMAL(14, 2)) AS revenue_diff_scd2_minus_scd1,
       ROUND(100.0 * (revenue_scd2 - revenue_scd1) / NULLIF(revenue_scd1, 0), 2) AS diff_pct_of_scd1
FROM joined
ORDER BY branch_name;
