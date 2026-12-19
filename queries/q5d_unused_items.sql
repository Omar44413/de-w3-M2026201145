-- 5(d) Heç vaxt istifadə olunmamış (satılmamış) filmlər — anti-join.
-- LEFT JOIN ... IS NULL: dim_item-ın bütün sətirləri saxlanılır, faktda
-- uyğun item_key olmayanlar süzülür. (NOT EXISTS və ya EXCEPT ekvivalentdir.)

WITH used_items AS (
    SELECT DISTINCT item_key
    FROM fact_event
)
SELECT i.item_key,
       i.item_id,
       i.title,
       i.category,
       i.price
FROM dim_item AS i
LEFT JOIN used_items AS u ON u.item_key = i.item_key
WHERE u.item_key IS NULL
ORDER BY i.item_id;
