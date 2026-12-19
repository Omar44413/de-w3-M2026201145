-- 5(a) Filiallar üzrə aylıq hadisə sayı və gəlir (CTE ilə).
-- Parametr: :year — hesabat ili (dim_date.year).
-- Qeyd: burada fact_event.branch_key istifadə olunur — bu, satışın baş verdiyi
-- filialdır (tamaşaçının yaşayış filialı deyil).

WITH monthly AS (
    SELECT d.year,
           d.month,
           b.branch_name,
           COUNT(*)                     AS events,
           SUM(f.quantity)              AS tickets,
           CAST(ROUND(SUM(f.revenue), 2) AS DECIMAL(14, 2)) AS revenue
    FROM fact_event AS f
    JOIN dim_date   AS d ON d.date_key   = f.date_key
    JOIN dim_branch AS b ON b.branch_key = f.branch_key
    WHERE d.year = CAST(:year AS SMALLINT)
    GROUP BY d.year, d.month, b.branch_name
)
SELECT year,
       month,
       branch_name,
       events,
       tickets,
       revenue
FROM monthly
ORDER BY month, branch_name;
