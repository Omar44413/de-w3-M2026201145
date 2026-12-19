-- 5(c) Filiallar üzrə aylıq gəlir artımı (%), LAG ilə əvvəlki ayla müqayisə.
-- Parametr: :year — hesabat ili.
-- İlk ay (yanvar) üçün əvvəlki ay yoxdur → growth_pct NULL.
-- NULLIF(prev_revenue, 0) sıfıra bölmənin qarşısını alır.

WITH monthly AS (
    SELECT d.year,
           d.month,
           b.branch_name,
           SUM(f.revenue) AS revenue
    FROM fact_event AS f
    JOIN dim_date   AS d ON d.date_key   = f.date_key
    JOIN dim_branch AS b ON b.branch_key = f.branch_key
    WHERE d.year = CAST(:year AS SMALLINT)
    GROUP BY d.year, d.month, b.branch_name
),
with_previous AS (
    SELECT year,
           month,
           branch_name,
           revenue,
           LAG(revenue) OVER (PARTITION BY branch_name ORDER BY year, month) AS prev_revenue
    FROM monthly
)
SELECT year,
       month,
       branch_name,
       CAST(ROUND(revenue, 2) AS DECIMAL(14, 2)) AS revenue,
       CAST(ROUND(prev_revenue, 2) AS DECIMAL(14, 2)) AS prev_revenue,
       ROUND(100.0 * (revenue - prev_revenue) / NULLIF(prev_revenue, 0), 2) AS growth_pct
FROM with_previous
ORDER BY branch_name, month;
