# 6) SQL injection — köhnə (concat) vs parametrləşdirilmiş sorğu

- Test bazası: `data/db/w3_injection_test_2026201145.duckdb` (hər hücumdan əvvəl yenidən qurulur, sonda silinir)
- Hücumlar: 5, işləyən (unsafe): 5, bloklanan (safe): 5

| id | payload | unsafe sətir | unsafe nəticə | safe sətir | safe nəticə |
| --- | --- | --- | --- | --- | --- |
| normal | `Xətai` | 1 | Xətai | 1 | Xətai |
| or_tautology | `Xətai' OR '1'='1` | 3 | Nərimanov, Nəsimi, Xətai | 0 | 0 sətir |
| comment_tautology | `Xətai' OR '1'='1' --` | 3 | Nərimanov, Nəsimi, Xətai | 0 | 0 sətir |
| union_leak | `Xətai' UNION ALL SELECT 999, 'HACKED', 0, CAST(0 AS DECIMAL(14, 2)) --` | 2 | HACKED, Xətai | 0 | 0 sətir |
| blind_false | `Xətai' AND 1=0 --` | 0 | — | 0 | 0 sətir |
| stacked_drop | `Xətai'; DROP TABLE dim_branch; --` | 1 | Xətai · dim_branch SİLİNDİ | 0 | 0 sətir |

## Təhlükəsiz (parametrləşdirilmiş) sorğu şablonu

```sql
SELECT b.branch_key,
       b.branch_name,
       (SELECT COUNT(*) FROM fact_event AS f WHERE f.branch_key = b.branch_key) AS events,
       (SELECT CAST(ROUND(SUM(f.revenue), 2) AS DECIMAL(14, 2)) FROM fact_event AS f WHERE f.branch_key = b.branch_key) AS revenue
FROM dim_branch AS b
WHERE b.branch_name = :branch_name
ORDER BY b.branch_key
```

SQLAlchemy `text()` bu sorğunu DuckDB-yə hazırlanmış ifadə (prepared statement) kimi göndərir;
`:branch_name` yerinə istifadəçi mətni yalnız **dəyər** kimi bağlanır, SQL kodu kimi icra olunmur.
