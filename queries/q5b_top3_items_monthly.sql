-- 5(b) Hər ay üçün TOP-3 film (gəlirə görə), DENSE_RANK + QUALIFY ilə.
-- Parametrlər: :year — hesabat ili; :top_n — seçilən element sayı (3).
--
-- Niyə DENSE_RANK, RANK deyil?
--   * RANK bərabər gəlirlərə eyni yer verir və növbəti yeri buraxır: iki film
--     3-cü yeri bölüşərsə, RANK(…,3) iki sətir qaytarır (3,3) və nəticə 3 yox,
--     4 film ola bilər; həmçinin bərabərlik sıxsdırıcı seçimi subyektiv edir.
--   * DENSE_RANK bərabər gəlirlərə eyni dərəcə verir, amma yer atlamır:
--     "top_n dərəcə" dəqiq :top_n fərqli gəlir səviyyəsi deməkdir.
--   * Bərabərlik pozucu (tie-breaker) yalnız nəticənin göstərilmə sırasındadır
--     (item_id), rəqəmi dəyişmir.
-- QUALIFY pəncərə funksiyasını WHERE kimi alt-sorğusuz süzməyə imkan verir.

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
       DENSE_RANK() OVER (PARTITION BY year, month ORDER BY revenue DESC) AS revenue_rank,
       item_id,
       title,
       category,
       events,
       tickets,
       revenue
FROM item_monthly
QUALIFY DENSE_RANK() OVER (PARTITION BY year, month ORDER BY revenue DESC) <= CAST(:top_n AS INTEGER)
ORDER BY month, revenue_rank, revenue DESC, item_id;
