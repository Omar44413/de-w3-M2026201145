-- 5(d) əlavə kəsim: yalnız :since tarixindən sonra (son 14 gündə) heç satılmayan filmlər.
-- Anti-join (LEFT JOIN ... IS NULL) yalnız tarix pəncərəsindəki satışlara qarşı.
-- Parametr: :since — ISO tarix (YYYY-MM-DD), daxil olmaqla (default: max tarix − 13 gün).
-- Bütün tarix üzrə cavab 0 sətirdir (300 filmdən hamısı satılıb); bu kəsim
-- anti-join-in işlədiyini boş olmayan nəticə ilə göstərir.

WITH used_since AS (
    SELECT DISTINCT f.item_key
    FROM fact_event AS f
    JOIN dim_date AS d ON d.date_key = f.date_key
    WHERE d.full_date >= CAST(:since AS DATE)
)
SELECT i.item_key,
       i.item_id,
       i.title,
       i.category,
       i.price
FROM dim_item AS i
LEFT JOIN used_since AS u ON u.item_key = i.item_key
WHERE u.item_key IS NULL
ORDER BY i.item_id;
