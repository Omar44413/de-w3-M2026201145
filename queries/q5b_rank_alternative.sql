-- 5(b) müqayisə üçün alternativ: eyni hesablama RANK ilə.
-- Məqsəd: DENSE_RANK seçiminin nəticəyə təsirini göstərmək (bərabər gəlirlər
-- olduqda RANK yer atlayır və TOP-N-də dəyişiklik yarada bilər).

WITH item_monthly AS (
    SELECT d.year,
           d.month,
           i.item_key,
           i.item_id,
           i.title,
           i.category,
           COUNT(*)                       AS events,
           SUM(f.quantity)                AS tickets,
           CAST(ROUND(SUM(f.revenue), 2) AS DECIMAL(14, 2)) AS revenue
    FROM fact_event AS f
    JOIN dim_date AS d ON d.date_key = f.date_key
    JOIN dim_item AS i ON i.item_key = f.item_key
    WHERE d.year = CAST(:year AS SMALLINT)
    GROUP BY d.year, d.month, i.item_key, i.item_id, i.title, i.category
)
SELECT year,
       month,
       RANK() OVER (PARTITION BY year, month ORDER BY revenue DESC) AS revenue_rank,
       item_id,
       title,
       category,
       events,
       tickets,
       revenue
FROM item_monthly
QUALIFY RANK() OVER (PARTITION BY year, month ORDER BY revenue DESC) <= CAST(:top_n AS INTEGER)
ORDER BY month, revenue_rank, revenue DESC, item_id;
