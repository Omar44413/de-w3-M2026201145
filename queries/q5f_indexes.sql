-- 5(f) İndekslər: ən yavaş sorğunun (results/query_timings.json üzrə ən yüksək
-- medianlı q5 sorğusu) planını EXPLAIN ANALYZE ilə indeksdən ƏVVƏL və SONRA
-- müqayisə etmək üçün.
-- Skript təkrar işə salına bilər: əvvəlcə köhnə indeksləri silir, sonra yaradır.
-- (DuckDB-də indekslər ART-dır; aşağıdakılar join və filtr açarlarını əhatə edir.)

DROP INDEX IF EXISTS idx_fact_event_date_key;
DROP INDEX IF EXISTS idx_fact_event_branch_key;
DROP INDEX IF EXISTS idx_fact_event_item_key;
DROP INDEX IF EXISTS idx_fact_event_person_key;
DROP INDEX IF EXISTS idx_dim_date_year_month;
DROP INDEX IF EXISTS idx_dim_person_person_current;

CREATE INDEX idx_fact_event_date_key   ON fact_event (date_key);
CREATE INDEX idx_fact_event_branch_key ON fact_event (branch_key);
CREATE INDEX idx_fact_event_item_key   ON fact_event (item_key);
CREATE INDEX idx_fact_event_person_key ON fact_event (person_key);
CREATE INDEX idx_dim_date_year_month   ON dim_date (year, month);
CREATE INDEX idx_dim_person_person_current ON dim_person (person_id, is_current);
