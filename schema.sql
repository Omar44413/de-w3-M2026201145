-- =====================================================================
-- Həftə 3 — Ulduz sxemi (DuckDB)
-- Tələbə: Ömər Əfəndi · ID: M2026201145 · Domen: kinoteatr
--
-- Fakt dənəvərliyi: 1 sətir fact_event = 1 bilet satışı hadisəsi
-- (bir tamaşaçı, bir film, bir filial, bir tarix, quantity ədəd bilet).
--
-- Ölçülər: dim_date, dim_person (SCD tip 2), dim_item, dim_branch.
-- Bütün cədvəllərdə PK, xarici açarlar (FK), NOT NULL və CHECK var.
-- =====================================================================

-- Surroqat açarlar üçün ardıcıllıqlar (dim_branch, dim_item, dim_person)
CREATE SEQUENCE seq_branch_key START 1;
CREATE SEQUENCE seq_item_key START 1;
CREATE SEQUENCE seq_person_key START 1;

-- ---------------------------------------------------------------------
-- dim_date — təqvim ölçüsü; date_key = YYYYMMDD (ağıllı açar)
-- ---------------------------------------------------------------------
CREATE TABLE dim_date (
    date_key    INTEGER  PRIMARY KEY,
    full_date   DATE     NOT NULL UNIQUE,
    year        SMALLINT NOT NULL CHECK (year BETWEEN 2000 AND 2100),
    quarter     SMALLINT NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month       SMALLINT NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name  VARCHAR  NOT NULL,
    day         SMALLINT NOT NULL CHECK (day BETWEEN 1 AND 31),
    day_of_week SMALLINT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    is_weekend  BOOLEAN  NOT NULL
);

-- ---------------------------------------------------------------------
-- dim_branch — kinoteatr filialları (Xətai, Nəsimi, Nərimanov)
-- ---------------------------------------------------------------------
CREATE TABLE dim_branch (
    branch_key  INTEGER PRIMARY KEY DEFAULT nextval('seq_branch_key'),
    branch_name VARCHAR NOT NULL UNIQUE
);

-- ---------------------------------------------------------------------
-- dim_item — filmlər (item_id təbii açar, item_key surroqat açar)
-- ---------------------------------------------------------------------
CREATE TABLE dim_item (
    item_key INTEGER       PRIMARY KEY DEFAULT nextval('seq_item_key'),
    item_id  INTEGER       NOT NULL UNIQUE,
    title    VARCHAR       NOT NULL,
    category VARCHAR       NOT NULL CHECK (category IN ('A', 'B', 'C', 'D')),
    price    DECIMAL(10,2) NOT NULL CHECK (price > 0)
);

-- ---------------------------------------------------------------------
-- dim_person — tamaşaçılar, SCD tip 2
-- Versiya [valid_from, valid_to) yarım-açıq aralığında etibarlıdır.
-- Cari versiya: is_current = TRUE və valid_to = 9999-12-31.
-- ---------------------------------------------------------------------
CREATE TABLE dim_person (
    person_key  INTEGER PRIMARY KEY DEFAULT nextval('seq_person_key'),
    person_id   INTEGER NOT NULL,
    name        VARCHAR NOT NULL,
    branch_key  INTEGER NOT NULL,
    plan        VARCHAR NOT NULL CHECK (plan IN ('standart', 'premium')),
    valid_from  DATE    NOT NULL,
    valid_to    DATE    NOT NULL,
    is_current  BOOLEAN NOT NULL,
    CONSTRAINT fk_person_branch FOREIGN KEY (branch_key) REFERENCES dim_branch (branch_key),
    CONSTRAINT uq_person_version UNIQUE (person_id, valid_from),
    CONSTRAINT chk_person_interval CHECK (valid_from < valid_to),
    CONSTRAINT chk_person_current CHECK (
        (is_current = TRUE AND valid_to = DATE '9999-12-31')
        OR (is_current = FALSE AND valid_to < DATE '9999-12-31')
    )
);

-- ---------------------------------------------------------------------
-- fact_event — bilet satışı faktı
-- person_key hadisə tarixində etibarlı olan dim_person versiyasına işarə edir.
-- branch_key hadisənin (satışın) filialıdır, tamaşaçının yaşayış filialı deyil.
-- revenue = quantity × unit_price (CHECK ilə təsdiqlənir).
-- ---------------------------------------------------------------------
CREATE TABLE fact_event (
    event_id   INTEGER       PRIMARY KEY,
    date_key   INTEGER       NOT NULL,
    person_key INTEGER       NOT NULL,
    item_key   INTEGER       NOT NULL,
    branch_key INTEGER       NOT NULL,
    quantity   SMALLINT      NOT NULL CHECK (quantity BETWEEN 1 AND 4),
    unit_price DECIMAL(10,2) NOT NULL CHECK (unit_price > 0),
    revenue    DECIMAL(12,2) NOT NULL CHECK (revenue = quantity * unit_price),
    CONSTRAINT fk_event_date   FOREIGN KEY (date_key)   REFERENCES dim_date (date_key),
    CONSTRAINT fk_event_person FOREIGN KEY (person_key) REFERENCES dim_person (person_key),
    CONSTRAINT fk_event_item   FOREIGN KEY (item_key)   REFERENCES dim_item (item_key),
    CONSTRAINT fk_event_branch FOREIGN KEY (branch_key) REFERENCES dim_branch (branch_key)
);

-- İndekslər qəsdən burada deyil: 5(f) tapşırığında EXPLAIN ANALYZE ilə
-- indeksdən əvvəl/sonra müqayisə etmək üçün queries/q5f_indexes.sql-də yaradılır.
