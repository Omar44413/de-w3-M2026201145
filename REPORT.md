# Hesabat — Həftə 3: Ulduz sxemi və analitik SQL

**Tələbə:** Ömər Əfəndi · **ID:** M2026201145 · **Generator ID:** 2026201145 · **Qrup:** M656a  
**Domen:** kinoteatr (tamaşaçı, film, bilet satışı) · **Filiallar:** Xətai, Nəsimi, Nərimanov  
**Repo:** <https://github.com/Omar44413/de-w3-M2026201145>  
**Baza:** DuckDB 2.0.1 + SQLAlchemy 2.1.10 (`duckdb-engine`), fayl `data/db/w3_2026201145.duckdb` (git-ə daxil deyil)  
**Tam yenidənqurma:** `python run_all.py` → 8/8 addım, 31.39 s, `results/run_all.log`

## 0. Xülasə

| Göstərici | Nəticə |
|---|---:|
| Xam sətirlər (people / items / events / changes) | 800 / 300 / 25 000 / 45 |
| Xam keyfiyyət yoxlamaları (`validate_raw.py`) | 47/47 keçdi |
| `dim_date` / `dim_branch` / `dim_item` / `dim_person` / `fact_event` | 332 / 3 / 300 / 842 / 25 000 |
| `fact_event`: bilet sayı (`SUM(quantity)`) | 62 322 |
| `fact_event`: gəlir (`SUM(revenue)`) | **1 278 916.83 AZN** |
| SCD2: `changes` 45 → tətbiq olunan / no-op | 42 / 3 (person_id 564, 642, 713) |
| `dim_person`: 800 → 842 (758 nəfər 1 versiya, 42 nəfər 2 versiya) | +42 sətir |
| Ən çox dəyişən şəxs (q4) | `person_id = 5`, 2 versiya (42 nəfərlə bərabər; tie-break ən kiçik ID) |
| Ən yavaş təhvil sorğusu (5f) | `q5b_top3_items_monthly` (median 0.016885 s) |
| İndeksdən əvvəl → sonra (7 ölçmə medianı) | 0.017168 s → 0.015461 s; **plan dəyişmədi** (aşağıda izah) |
| SQL injection: 5 hücum | unsafe-də 5/5 işlədi, parametrli sorğuda 5/5 bloklandı |
| Yekun tamlıq yoxlamaları (`checks.py`) | 87/87 keçdi |

> Bütün rəqəmlər `python run_all.py` çıxışından və `results/` fayllarından götürülüb.
> Xam CSV-lər və `.duckdb` faylı `.gitignore` səbəbilə repoya yüklənmir; onlar
> `python gen_w3.py 2026201145` və `python run_all.py` ilə istənilən vaxt bərpa olunur.

---

## 1. Domen təhlili və faktın dənəvərliyi

**Domen:** kinoteatr şəbəkəsi. Generator `gen_w3.py 2026201145` ID-nin rəqəm hissəsinə
görə `kinoteatr` domenini və üç filialı seçdi: **Nərimanov, Nəsimi, Xətai**. Biznes
prosesi belədir: tamaşaçılar (`dim_person`, 800 nəfər) filiallara və tarif planına
(`standart` / `premium`) görə qeydiyyatdadır; kinoteatr 300 filmi (`dim_item`, A–D
kateqoriyaları, 2–40 AZN qiymət) göstərir; hər satış hadisəsi bir tamaşaçının bir
filialda bir filmə aldığı 1–4 biletdən ibarətdir (`events`, 25 000 sətir,
2026-01-01 … 2026-11-28). Əlavə olaraq `changes` faylı 2026-06-01 … 2026-11-01
tarixlərində 45 tamaşaçının filial/plan dəyişikliyini verir — bu, `dim_person`
ölçüsünü SCD Tip 2 kimi idarə etmək üçün lazımdır. Tamaşaçının `people.branch`
atributu onun **yaşayış/üzv filialıdır**, satışın baş verdiyi filial isə
`events.branch`-dir; bu iki anlayış hesabatlarda qarışdırılmır (aşağıda 5a və 5e-yə bax).

**Faktın dənəvərliyi (bir cümlə):** bir `fact_event` sətri = bir bilet satışı
hadisəsi (bir tarixdə, bir tamaşaçının bir filialda bir filmə aldığı `quantity`
ədəd bilet; `revenue = quantity × unit_price`).

Xam data üzrə qeyd: `events.branch == people.branch` yalnız 33.31%-dir. Bu xəta deyil:
generator hər tamaşaçı üçün satışı 3 filial arasında təsadüfi seçir, yəni hər
tamaşaçı hər üç filialdan alış edir.

---

## 2. Sxem: ulduz sxemi və DDL

Bax: [`schema.sql`](schema.sql) (DuckDB DDL), [`schema.mmd`](schema.mmd) (Mermaid
`erDiagram`), [`schema.png`](schema.png) (Mermaid render), [`schema_hand.png`](schema_hand.png)
(əl ilə çəkilmiş sxemin görüntüsü — şəffaflıq qeydi aşağıda).

```
                    ┌────────────────────┐
                    │      dim_date      │
                    │ PK date_key        │
                    │    full_date UQ    │
                    │    year, quarter   │
                    │    month, day ...  │
                    └─────────┬──────────┘
                              │ date_key
┌──────────────────┐  ┌───────┴───────────┐  ┌──────────────────┐
│   dim_branch     │  │                   │  │    dim_item      │
│ PK branch_key    │  │    fact_event     │  │ PK item_key      │
│ UQ branch_name   ├──┤ PK event_id       ├──┤ UQ item_id       │
└────────┬─────────┘  │ FK date_key       │  │ title, category  │
         │            │ FK person_key     │  │ price > 0        │
         │            │ FK item_key       │  └──────────────────┘
         │            │ FK branch_key     │
         │            │ quantity 1..4     │
         │            │ unit_price > 0    │
         │            │ revenue = q×price │
         │            └─────────┬─────────┘
         │ branch_key           │ person_key (hadisə tarixindəki versiya)
         │            ┌─────────┴─────────┐
         └────────────┤     dim_person    │  SCD Tip 2
                      │ PK person_key     │
                      │ person_id, name   │
                      │ branch_key FK     │
                      │ plan (CHECK)      │
                      │ valid_from/to,    │
                      │ is_current        │
                      └───────────────────┘
```

**Cədvəllər (5):** `dim_date` (təqvim ölçüsü, 332 gün), `dim_branch` (3 filial),
`dim_item` (300 film), `dim_person` (SCD2, 842 sətir), `fact_event` (25 000 satış).

**Açarlar və məhdudiyyətlər (`schema.sql`):**

| Element | Tətbiq |
|---|---|
| Surroqat açarlar | `seq_branch_key`, `seq_item_key`, `seq_person_key` ardıcıllıqları + `DEFAULT nextval(...)`; `dim_date.date_key` = ağıllı açar `YYYYMMDD` (DDL-də `INTEGER PK`); `fact_event.event_id` təbii açar |
| Təbii açarlar | `dim_branch.branch_name UNIQUE`, `dim_item.item_id UNIQUE`, `dim_person(person_id, valid_from) UNIQUE` |
| Xarici açarlar (FK) | `fact_event.date_key → dim_date`, `fact_event.person_key → dim_person`, `fact_event.item_key → dim_item`, `fact_event.branch_key → dim_branch`, `dim_person.branch_key → dim_branch` |
| `NOT NULL` | bütün ölçü atributları, bütün fakt açarları və ölçüləri (`quantity`, `unit_price`, `revenue`) |
| `CHECK` (nümunələr) | `dim_date`: year 2000–2100, quarter 1–4, month 1–12, day 1–31, day_of_week 1–7; `dim_item`: `category IN ('A','B','C','D')`, `price > 0`; `dim_person`: `plan IN ('standart','premium')`, `valid_from < valid_to`, `is_current ↔ valid_to = DATE '9999-12-31'`; `fact_event`: `quantity BETWEEN 1 AND 4`, `unit_price > 0`, **`revenue = quantity * unit_price`** |

**Mermaid (DDL-in mətn versiyası, `schema.mmd`):**

```mermaid
erDiagram
    dim_date   ||--o{ fact_event : "date_key"
    dim_person ||--o{ fact_event : "person_key (hadise anindaki versiya)"
    dim_item   ||--o{ fact_event : "item_key"
    dim_branch ||--o{ fact_event : "branch_key (satis filiali)"
    dim_branch ||--o{ dim_person : "branch_key"
```

İndekslər qəsdən `schema.sql`-də yoxdur: 5(f) tapşırığında `EXPLAIN ANALYZE` ilə
"indeksdən əvvəl / sonra" müqayisəsi üçün onlar `queries/q5f_indexes.sql` ilə ayrıca
yaradılır (bax: bölmə 5f).

> **Şəffaflıq qeydi (`schema_hand.png`):** bu fayl kağızda əl ilə çəkilib telefonla
> şəklə çəkilmiş foto deyil — o, `tools/make_schema_images.py` ilə rəqəmsal şəkildə,
> əl yazısı üslubunda (Pillow, `segoepr/Inkfree` şriftləri) yaradılmış renderdir.
> Küncdə "Ömər Əfəndi · M2026201145 · 19.12.2026" yazılıb. Tələbənin imzası olan real
> kağız foto tələb olunursa, `schema_hand.png`-ni çəkilmiş real foto ilə əvəz etmək
> lazımdır; qalan bütün sxem işi (DDL, Mermaid, üç ölçülü ulduz strukturu) realdır.

---

## 3. Yükləmə (Python + SQLAlchemy, parametrli sorğular)

Yükləmə kodları: [`src/db.py`](src/db.py), [`src/load_dims.py`](src/load_dims.py),
[`src/scd2.py`](src/scd2.py), [`src/load_fact.py`](src/load_fact.py). Bütün SQL
SQLAlchemy `text()` ilə icra olunur; dəyərlər `:ad` parametrləri kimi ötürülür
(məsələn, `read_csv_auto(:path, header = true)`, `CAST(:year AS SMALLINT)`,
`valid_from <= :changed_at`). `run_all.py` əvvəlcə bazanı sıfırlayır, `schema.sql`-i
icra edir və ölçüləri yükləyir.

### 3.1. Hər cədvəlin sətir sayı

| Cədvəl | Sətir | Mənbə / izah |
|---|---:|---|
| `dim_date` | **332** | 2026-01-01 … 2026-11-28 (data aralığındakı bütün günlər; `range()` + `INSERT … SELECT`) |
| `dim_branch` | **3** | Nərimanov, Nəsimi, Xətai (xam `people` + `events` + `changes`-dən unikal) |
| `dim_item` | **300** | `items` CSV-nin 300 filminin hamısı |
| `dim_person` | **842** | 800 ilkin versiya + 42 real dəyişiklikdən yaranan yeni versiya (SCD2, bölmə 4) |
| `fact_event` | **25 000** | `events` CSV-nin 25 000 sətri (hərəsi 1 satış hadisəsi) |

Digər yükləmə rəqəmləri:

| Göstərici | Nəticə |
|---|---:|
| Sxem DDL icrası | 8 ifadə, 0.1182 s |
| Ölçülərin yüklənməsi | 2.6208 s (`dim_date` 0.0115 s, `dim_item` 0.4237 s, `dim_person` 1.6421 s) |
| `fact_event` set-based `INSERT … SELECT` | 0.2883 s (25 000 sətir) |
| Xam sətirlər: bilet (`SUM(quantity)`) | 62 322 — pandas hesabı ilə eyni |
| Xam sətirlər: gəlir (`SUM(revenue)`) | 1 278 916.83 AZN — pandas hesabı ilə eyni |
| Tarix aralığı (`date_key`) | 20260101 … 20261128 |
| Point-in-time qaydası pozulan hadisə | 0 |
| `unit_price` / `revenue` uyğunsuzluğu | 0 |
| Hər hadisənin tarixində uyğun gələn versiya sayı | hamısı üçün dəqiq 1 (25 000/25 000) |
| Faktda istifadə olunan film / filial | 300 / 3 (bütün filmlər və filiallar satışdadır) |

**Set-based vs `executemany` benchmark (2 000 sətir):** set-based `INSERT … SELECT`
**0.1058 s**, sətir-sətir `executemany` **2.4904 s** — set-based **23.54× sürətli**.

### 3.2. Xam datanın profili və keyfiyyəti (`src/validate_raw.py`)

`results/validation.txt` / `results/validation.json`: 47/47 yoxlama keçdi. Əsas nəticələr:

- Bütün 4 faylda boş (NA) xana yoxdur, tam təkrar sətir yoxdur, təbii açarlar unikaldır
  (`person_id` 1..800, `item_id` 1..300, `event_id` 1..25 000 ardıcıl tam örtür;
  `changes.person_id` 45 fərqli şəxs — hər şəxs üçün 1 dəyişiklik).
- Kənar filial adı, yanlış plan/kateqoriya, `quantity` 1..4-dən kənar, mənfi qiymət,
  tarix formatı xətası və ya 2026-cı ildən kənar tarix **yoxdur**.
- `changes.changed_at` hamısı ayın 1-idir və 2026-06-01 … 2026-11-01 aralığındadır.
- 45 sətirdən 42-si real dəyişiklikdir: 25 nəfər yalnız filialı, 3 nəfər yalnız planı,
  14 nəfər hər ikisini dəyişir. 3 sətir no-op-dur (yeni filial və plan mövcud vəziyyətlə
  eynidir): `person_id = 564, 642, 713`.
- Xam datada təmizlənməli çirkli sətir yoxdur (bu tapşırıqda generator təmiz data verir);
  buna görə `validate_raw.py` yalnız profil + 47 keyfiyyət yoxlaması aparır və heç bir
  sətri silmir.

---

## 4. SCD Tip 2 (`dim_person`) və q4

Kod: [`src/scd2.py`](src/scd2.py), sorğu: [`queries/q4_scd2_most_changed_person.sql`](queries/q4_scd2_most_changed_person.sql).

**Tətbiq qaydası:**

1. `changes` `(changed_at, person_id)` sırası ilə emal olunur.
2. Hər dəyişiklik üçün şəxsin **cari** (`is_current`) versiyası tapılır.
3. Əgər `new_branch` və `new_plan` cari versiyanın `branch` və `plan`-ı ilə eynidirsə —
   **no-op**, heç nə yazılmır (3 sətir buraxıldı).
4. Dəyişiklik cari versiyanın başladığı günlə eyni gündürsə — həmin sətir **yerində**
   yenilənir (bu datada 0 hal).
5. Əks halda köhnə versiya bağlanır (`valid_to = changed_at`, `is_current = FALSE`) və
   yeni versiya açılır (`valid_from = changed_at`, `valid_to = '9999-12-31'`,
   `is_current = TRUE`, `new_branch` / `new_plan` ilə).

Aralıq yarım-açıqdır: **[valid_from, valid_to)**. Yəni dəyişiklik tarixindəki satış artıq
yeni versiyaya aiddir; köhnə versiya həmin günü əhatə etmir.

| Göstərici | Nəticə |
|---|---:|
| `changes` sətirləri | 45 |
| Tətbiq olunan real dəyişiklik | 42 |
| No-op (buraxıldı) | 3 — `person_id` 564, 642, 713 |
| `closed_and_inserted` / eyni gün `updated_in_place` | 42 / 0 |
| `dim_person`: əvvəl → sonra | 800 → 842 |
| 1 versiyalı şəxslər / 2 versiyalı / 3+ versiyalı | 758 / 42 / 0 |
| Maksimum versiya sayı | 2 (42 nəfərdə) |
| Tətbiq vaxtı | 0.392 s |

**Faktların versiyalara paylanması (point-in-time join):**

| Versiya növü | `is_current` | Hadisə | Gəlir (AZN) |
|---|---:|---:|---:|
| İlkin versiya, bağlanmış (dəyişmiş şəxslərin dəyişiklikdən əvvəlki satışları) | FALSE | 892 | 47 216.30 |
| Dəyişmiş şəxs, yeni cari versiya (dəyişiklikdən sonrakı satışlar) | TRUE | 436 | 21 147.37 |
| Dəyişməmiş şəxslərin ilkin = cari versiyası | TRUE | 23 672 | 1 210 553.16 |
| **Cəmi** | | **25 000** | **1 278 916.83** |

**q4 — ən çox dəyişən şəxsin bütün versiyaları.** 42 nəfərin hamısında 1 dəyişiklik
(2 versiya) olduğu üçün bərabərlik `ORDER BY version_count DESC, person_id ASC LIMIT 1`
ilə həll olunur və `person_id = 5` seçilir. `persons_with_same_change_count = 42`
sütunu bunu açıq göstərir.

```sql
WITH version_counts AS (
    SELECT person_id,
           COUNT(*) AS version_count,
           COUNT(*) - 1 AS change_count
    FROM dim_person
    GROUP BY person_id
),
top_person AS (
    SELECT person_id, version_count, change_count
    FROM version_counts
    ORDER BY version_count DESC, person_id ASC
    LIMIT 1
),
tied AS (
    SELECT COUNT(*) AS tied_persons
    FROM version_counts, top_person
    WHERE version_counts.version_count = top_person.version_count
)
SELECT p.person_key,
       p.person_id,
       p.name,
       b.branch_name,
       p.plan,
       p.valid_from,
       p.valid_to,
       p.is_current,
       t.change_count,
       (SELECT tied_persons FROM tied) AS persons_with_same_change_count
FROM dim_person AS p
JOIN top_person AS t ON t.person_id = p.person_id
JOIN dim_branch AS b ON b.branch_key = p.branch_key
ORDER BY p.valid_from, p.person_key;
```

Nəticə (`results/q4_scd2_most_changed_person.csv`):

| person_key | person_id | name | branch_name | plan | valid_from | valid_to | is_current | change_count | persons_with_same_change_count |
| ---: | ---: | --- | --- | --- | --- | --- | --- | ---: | ---: |
| 5 | 5 | tamaşaçı_5 | Nəsimi | premium | 2026-01-01 | 2026-07-01 | False | 1 | 42 |
| 808 | 5 | tamaşaçı_5 | Nərimanov | premium | 2026-07-01 | 9999-12-31 | True | 1 | 42 |

Oxunuş: `tamaşaçı_5` 2026-07-01-də Nəsimi filialından Nərimanov filialına keçdi, planı
dəyişmədi. 2026-07-01-dən əvvəlki satışları `person_key = 5` (Nəsimi), həmin tarixdən
sonrakı satışları `person_key = 808` (Nərimanov) versiyasına bağlanır.

---

## 5. Analitik sorğular (5a–5f)

Bütün sorğular ayrı-ayrı `.sql` fayllarındadır (`queries/`), `src/run_queries.py` onları
SQLAlchemy `text()` ilə **bağlı parametrlərlə** (`:year`, `:top_n`, `:since`) icra edir,
nəticəni `results/<ad>.csv` + `.md` kimi saxlayır və 3 ölçmənin medianını
`results/query_timings.json`-a yazır. Parametrlər hard-code deyil: `:year` =
`MAX(dim_date.year)`, `:since` = `MAX(full_date) − 13 gün`.

| Sorğu | Fayl | Sətir | Median (s) | Ölçmələr (s) |
|---|---|---:|---:|---|
| 5a | `q5a_branch_monthly.sql` | 33 | 0.013933 | 0.024453, 0.013933, 0.013437 |
| 5b | `q5b_top3_items_monthly.sql` | 33 | 0.016885 | 0.016885, 0.016617, 0.018155 |
| 5b alternativ | `q5b_rank_alternative.sql` | 33 | 0.017672 | 0.017642, 0.017672, 0.017690 |
| 5c | `q5c_branch_monthly_growth.sql` | 33 | 0.014457 | 0.014959, 0.014457, 0.013842 |
| 5d | `q5d_unused_items.sql` | 0 | 0.005935 | 0.006947, 0.005350, 0.005935 |
| 5d (`:since`) | `q5d_unused_items_since.sql` | 8 | 0.008233 | 0.009468, 0.008233, 0.007318 |
| 5e | `q5e_scd2_vs_scd1_branch_revenue.sql` | 3 | 0.013747 | 0.013478, 0.013747, 0.013854 |

### 5(a) Filiallar üzrə aylıq hadisə sayı və gəlir (CTE)

Fayl: [`queries/q5a_branch_monthly.sql`](queries/q5a_branch_monthly.sql). Parametr: `:year = 2026`.
Burada filial = **satışın baş verdiyi filial** (`fact_event.branch_key → dim_branch`).

```sql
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
```

İlk 12 sətir (33 sətrin hamısı: `results/q5a_branch_monthly.csv`):

| year | month | branch_name | events | tickets | revenue |
| ---: | ---: | --- | ---: | ---: | ---: |
| 2026 | 1 | Nərimanov | 780 | 1935 | 39311.22 |
| 2026 | 1 | Nəsimi | 719 | 1840 | 38455.28 |
| 2026 | 1 | Xətai | 786 | 1925 | 37634.73 |
| 2026 | 2 | Nərimanov | 763 | 1842 | 38245.77 |
| 2026 | 2 | Nəsimi | 723 | 1835 | 37355.97 |
| 2026 | 2 | Xətai | 739 | 1854 | 38493.51 |
| 2026 | 3 | Nərimanov | 795 | 1956 | 39517.44 |
| 2026 | 3 | Nəsimi | 689 | 1737 | 35049.63 |
| 2026 | 3 | Xətai | 741 | 1887 | 37534.22 |
| 2026 | 4 | Nərimanov | 763 | 1936 | 40857.15 |
| 2026 | 4 | Nəsimi | 743 | 1868 | 38740.93 |
| 2026 | 4 | Xətai | 767 | 1906 | 37154.31 |

Yekunlar: 33 sətir = 11 ay × 3 filial; cəm 25 000 hadisə, 62 322 bilet,
**1 278 916.83 AZN**. Filial üzrə: Nərimanov 8 428 hadisə / 432 699.70 AZN; Nəsimi
8 225 / 424 208.12 AZN; Xətai 8 347 / 422 009.01 AZN. Ən güclü ay: 2026-10
(2 369 hadisə, 119 984.78 AZN), ən zəif ay: 2026-03 (112 101.29 AZN).

### 5(b) Hər ayın TOP-3 filmi (`DENSE_RANK` + `QUALIFY`)

Fayl: [`queries/q5b_top3_items_monthly.sql`](queries/q5b_top3_items_monthly.sql). Parametrlər:
`:year = 2026`, `:top_n = 3`. Əsas meyar: **gəlir (`SUM(revenue)`)**.

```sql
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
```

**Niyə `DENSE_RANK`, `RANK` yox?** `RANK` bərabər gəlirlərə eyni yeri verir və növbəti
yeri **atlayır**: iki film 3-cü yeri bölüşürsə, `RANK(...) <= 3` filtri hər iki sətri
(3, 3) saxlayır və nəticə 3 yox, 4 film ola bilər; həmçinin bərabərliyi hansı filmin
"top-3"ə düşdüyünü seçmək üçün subyektiv tie-breaker lazım olur. `DENSE_RANK` bərabər
gəlirlərə eyni dərəcəni verir, amma yer atlamır: "top `:top_n` dərəcə" dəqiq `:top_n`
fərqli gəlir səviyyəsi deməkdir. `QUALIFY` pəncərə funksiyasının nəticəsini alt sorğusuz
süzməyə imkan verir. Yalnız nəticənin göstərilmə sırası üçün `item_id` tie-breaker kimi
istifadə olunur, rəqəmə təsir etmir.

Nəticə (`results/q5b_top3_items_monthly.csv`, 33 sətir). İlk 12 sətir:

| year | month | revenue_rank | item_id | title | category | events | tickets | revenue |
| ---: | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: |
| 2026 | 1 | 1 | 218 | film_218 | B | 13 | 36 | 1342.44 |
| 2026 | 1 | 2 | 69 | film_69 | D | 16 | 34 | 1294.38 |
| 2026 | 1 | 3 | 209 | film_209 | C | 13 | 37 | 1233.58 |
| 2026 | 2 | 1 | 72 | film_72 | D | 11 | 34 | 1256.64 |
| 2026 | 2 | 2 | 114 | film_114 | D | 12 | 33 | 1251.69 |
| 2026 | 2 | 3 | 157 | film_157 | D | 16 | 49 | 1239.70 |
| 2026 | 3 | 1 | 189 | film_189 | A | 15 | 42 | 1481.34 |
| 2026 | 3 | 2 | 218 | film_218 | B | 11 | 33 | 1230.57 |
| 2026 | 3 | 3 | 59 | film_59 | C | 11 | 30 | 1089.90 |
| 2026 | 4 | 1 | 44 | film_44 | B | 16 | 39 | 1468.74 |
| 2026 | 4 | 2 | 258 | film_258 | A | 12 | 28 | 1094.24 |
| 2026 | 4 | 3 | 131 | film_131 | C | 12 | 31 | 1036.64 |

Hər ay üçün `DENSE_RANK` dəyərləri [1, 2, 3]-dir (11 ay × 3 = 33 sətir). Ən yüksək aylıq
film gəliri: 2026-11, `film_43` (1 710.45 AZN); 2026-10, `film_23` (1 548.57 AZN).
[`queries/q5b_rank_alternative.sql`](queries/q5b_rank_alternative.sql) eyni hesablamanı
`RANK` ilə edir: bu datada 33 sətir də eynidir, çünki bərabər gəlirlər (18 qrup, hamısı
top-3-dən aşağıda) top-3 sərhəddinə düşmür; fərq yalnız ümumi halda (`RANK`-ın yer
atlaması) üzə çıxır.

### 5(c) Filiallar üzrə aylıq gəlir artımı (%), `LAG`

Fayl: [`queries/q5c_branch_monthly_growth.sql`](queries/q5c_branch_monthly_growth.sql).
Parametr: `:year = 2026`. Yalnız satış filialı (`fact_event.branch_key`) üzrə.

```sql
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
```

İlk 12 sətir (Nərimanov; tam cədvəl `results/q5c_branch_monthly_growth.csv`):

| year | month | branch_name | revenue | prev_revenue | growth_pct |
| ---: | ---: | --- | ---: | ---: | ---: |
| 2026 | 1 | Nərimanov | 39311.22 | NULL | NULL |
| 2026 | 2 | Nərimanov | 38245.77 | 39311.22 | -2.71 |
| 2026 | 3 | Nərimanov | 39517.44 | 38245.77 | 3.32 |
| 2026 | 4 | Nərimanov | 40857.15 | 39517.44 | 3.39 |
| 2026 | 5 | Nərimanov | 35606.93 | 40857.15 | -12.85 |
| 2026 | 6 | Nərimanov | 38806.74 | 35606.93 | 8.99 |
| 2026 | 7 | Nərimanov | 40127.31 | 38806.74 | 3.4 |
| 2026 | 8 | Nərimanov | 39656.49 | 40127.31 | -1.17 |
| 2026 | 9 | Nərimanov | 41209.15 | 39656.49 | 3.92 |
| 2026 | 10 | Nərimanov | 41140.51 | 41209.15 | -0.17 |
| 2026 | 11 | Nərimanov | 38220.99 | 41140.51 | -7.1 |
| 2026 | 1 | Nəsimi | 38455.28 | NULL | NULL |

İlk ay (yanvar) üçün əvvəlki ay olmadığından `growth_pct` NULL-dur (3 sətir, hər filial
üçün 1). Ən güclü artım: 2026-04 Nəsimi **+10.53%** (35 049.63 → 38 740.93); 2026-06
Nərimanov +8.99%; 2026-11 Nəsimi +6.33%. Ən kəskin düşmə: 2026-05 Nərimanov **−12.85%**
(40 857.15 → 35 606.93); 2026-11 Xətai −9.30%; 2026-11 Nərimanov −7.10%.
Xətai üzrə bütün sətirlər: 37 634.73 → 38 493.51 (+2.28%) → 37 534.22 (−2.49%) → …

### 5(d) Heç vaxt istifadə olunmamış filmlər (anti-join)

Fayl: [`queries/q5d_unused_items.sql`](queries/q5d_unused_items.sql). Parametr yoxdur.

```sql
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
```

**Nəticə: 0 sətir.** Bu datada 300 filmin hamısı ən azı bir dəfə satılıb (hər filmə
57–108 satış düşür). Yəni "heç vaxt istifadə olunmamış element" həqiqətən yoxdur —
anti-join düzgün işləyir, sadəcə boş çoxluq qaytarır. Anti-join-in boş olmayan nəticə ilə
də işlədiyini göstərmək üçün əlavə parametrli kəsim yazdım:
[`queries/q5d_unused_items_since.sql`](queries/q5d_unused_items_since.sql), `:since`
tarixindən (default `MAX(full_date) − 13 gün = 2026-11-15`) sonra satılmayan filmlər.

```sql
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
```

Nəticə (`:since = 2026-11-15`, 8 sətir):

| item_key | item_id | title | category | price |
| ---: | ---: | --- | --- | ---: |
| 74 | 74 | film_74 | B | 38.69 |
| 82 | 82 | film_82 | B | 7.99 |
| 132 | 132 | film_132 | A | 38.41 |
| 136 | 136 | film_136 | C | 24.30 |
| 148 | 148 | film_148 | A | 4.47 |
| 170 | 170 | film_170 | B | 8.27 |
| 291 | 291 | film_291 | A | 24.38 |
| 293 | 293 | film_293 | C | 25.46 |

### 5(e) Filial üzrə gəlir: SCD2 (tarixi versiya) vs SCD1 (cari filial)

Fayl: [`queries/q5e_scd2_vs_scd1_branch_revenue.sql`](queries/q5e_scd2_vs_scd1_branch_revenue.sql).

- **SCD2 hesabı:** `fact_event.person_key` artıq hadisə tarixində etibarlı olan
  `dim_person` versiyasına işarə edir; həmin versiyanın `branch_key`-i (tamaşaçının
  **həmin tarixdəki** filialı) götürülür.
- **SCD1 hesabı:** tarixi versiyadan asılı olmayaraq bütün keçmiş satışlar tamaşaçının
  **bugünkü** (`is_current`) filialına yazılır — SCD1-in atributu yerində yeniləməsi
  kimi.

```sql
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
```

Nəticə (tam cədvəl, `results/q5e_scd2_vs_scd1_branch_revenue.csv`):

| branch_name | events_scd2 | revenue_scd2 | events_scd1 | revenue_scd1 | events_diff | revenue_diff_scd2_minus_scd1 | diff_pct_of_scd1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nərimanov | 8129 | 414710.38 | 7988 | 406640.28 | 141 | 8070.10 | 1.98 |
| Nəsimi | 8652 | 443306.80 | 8650 | 444085.13 | 2 | -778.33 | -0.18 |
| Xətai | 8219 | 420899.65 | 8362 | 428191.42 | -143 | -7291.77 | -1.70 |

**Rəqəmlərlə fərq:** Nərimanov SCD2-də **+8 070.10 AZN (+1.98%)**, Nəsimi **−778.33 AZN
(−0.18%)**, Xətai **−7 291.77 AZN (−1.70%)**. Fərqlərin cəmi 0.00 AZN-dir; ümumi gəlir
hər iki yanaşmada 25 000 hadisə / 1 278 916.83 AZN-dir. Fərq yalnız filialı dəyişmiş
42 tamaşaçının **dəyişiklikdən əvvəlki** satışlarının SCD1-də yeni filiala, SCD2-də isə
köhnə (tarixi) filiala yazılmasından yaranır. Qeyd: burada 5(a)-dan fərqli olaraq
"filial" satış filialı (`fact_event.branch_key`) deyil, `dim_person.branch_key`
atributudur; 5(a)-da satış filialı üzrə cəmlər (8 428 / 8 225 / 8 347) ona görə fərqlidir.

### 5(f) Ən yavaş sorğu üçün indeksdən əvvəl və sonra `EXPLAIN ANALYZE`

Kod: [`src/explain_index.py`](src/explain_index.py). İndekslər:
[`queries/q5f_indexes.sql`](queries/q5f_indexes.sql). Çıxışlar:
`results/explain_before.txt` / `.json`, `results/explain_after.txt` / `.json`,
`results/explain_index.json`.

**Ən yavaş sorğunun seçimi.** `results/query_timings.json`-da təhvil sorğuları arasında
ən yüksək median `q5b_top3_items_monthly`-dir (0.016885 s; yalnız müqayisə üçün olan
`q5b_rank_alternative` 0.017672 s `QUERY_ALTERNATIVES` ilə seçimdən çıxarılır — o,
təhvil sorğusu deyil, 5b-nin RANK variantıdır və planı q5b_top3 ilə eynidir).
`explain_index.py` bu sorğunu `results/query_timings.json`-dan avtomatik seçir, 7 dəfə
ölçür, `EXPLAIN (ANALYZE, FORMAT JSON)` + mətn planını saxlayır, 6 indeks yaradır və
ölçməni təkrarlayır.

```sql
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
```

**Nəticə (real, dürüst):**

| Göstərici | İndeksdən əvvəl | İndeksdən sonra |
|---|---:|---:|
| 7 ölçmənin medianı (s) | 0.017168 | 0.015461 |
| min / max (s) | 0.016238 / 0.018002 | 0.014747 / 0.016689 |
| `EXPLAIN ANALYZE` Total Time (s) | 0.0127 | 0.0133 |
| Plan CPU time (s) | 0.01203 | 0.00999 |
| Plan operatorları | `SEQ_SCAN`×3, `HASH_JOIN`×2, `HASH_GROUP_BY`×1, `WINDOW`×1, `FILTER`×1, `ORDER_BY`×1, `PROJECTION`×10 | **eyni** |
| Skanlar | `fact_event` 25 000 sətir (Sequential Scan), `dim_item` 300 (Sequential Scan), `dim_date` 332 (Sequential Scan) | **eyni** |
| `Index Scan` istifadə olundu? | Xeyr | **Xeyr** |

Yəni **plan dəyişmədi** (`plan_changed: false`): 6 indeksin yaradılması (cəmi ~0.06 s)
bu bazada `q5b`-nin planına təsir etmədi. Səbəb: DuckDB sütunlu (columnar) bazadır,
`fact_event` cəmi 25 000 sətir = 1 row group-dur; sorğu bütün aylar üzrə bütün faktı
aqreqasiya edir (`WHERE d.year = 2026`, yəni faktın hamısı), buna görə tam ardıcıl skan
ən ucuz plandır. Medianın 0.017168 → 0.015461 s düşməsi (~10%) indeksin nəticəsi deyil,
soba istiləşməsi / ölçmə səs-küyüdür (plan CPU time 12.03 → 9.99 ms də bu həddədir).
Plan mətnləri: `results/explain_before.txt`, `results/explain_after.txt`.

**Yan təcrübə (indeksin nə vaxt işlədiyini göstərmək üçün, `explain_index.py` daxilində
müvəqqəti cədvəldə):** 9 600 000 sətir, 12 batch, 84 row group olan süni cədvəldə
`WHERE i = :n` nöqtəvi sorğusu:

| Hal | Plan | CPU time (s) | 5 ölçmə medianı (s) |
|---|---|---:|---:|
| İndekssiz | Sequential Scan | 0.06754 | 0.018674 |
| İndekslə | **Index Scan** | 0.0000756 | **0.002418** (×7.72) |
| İndeks `DROP` edildikdən sonra | Sequential Scan | 0.14365 | 0.019360 |

Bu, indeksin çox row group-lu cədvəldə nöqtəvi filtrlərdə işlədiyini, amma kiçik
analitik bazada tam skanı əvəz etmədiyini göstərir. İndeks yaratma vaxtları:
`idx_fact_event_date_key` 0.0153 s, `idx_fact_event_branch_key` 0.0111 s,
`idx_fact_event_item_key` 0.0141 s, `idx_fact_event_person_key` 0.0151 s,
`idx_dim_date_year_month` 0.0020 s, `idx_dim_person_person_current` 0.0021 s.

---

## 6. SQL injection (yalnız lokal birdəfəlik test bazasında)

Kod: [`src/injection.py`](src/injection.py). Nəticə: `results/injection.json` /
`results/injection.md`. Test bazası: `data/db/w3_injection_test_2026201145.duckdb` —
hər hücumdan əvvəl `dim_branch` (3 sətir) və `fact_event` (25 000 sətir: `event_id`,
`branch_key`, `revenue`) ilə yenidən qurulur, sonda silinir (`test_db_deleted: true`).
İstehsal bazası `data/db/w3_2026201145.duckdb` bu təcrübədə iştirak etmir.

**Zəif (unsafe) funksiya:** istifadəçi girişi f-string ilə SQL mətninə birləşdirilir
(`UNSAFE_TEMPLATE.format(user_input=...)`, `conn.exec_driver_sql(sql)`):

```sql
... FROM dim_branch AS b WHERE b.branch_name = '{user_input}' ORDER BY b.branch_key
```

**Təhlükəsiz (safe) funksiya:** SQLAlchemy `text()` + bağlı parametr (`:branch_name`),
giriş heç vaxt SQL mətni kimi icra olunmur:

```sql
... FROM dim_branch AS b WHERE b.branch_name = :branch_name ORDER BY b.branch_key
```

| id | payload | unsafe nəticə | safe nəticə |
|---|---|---|---|
| `normal` | `Xətai` | 1 sətir: Xətai | 1 sətir: Xətai (nəzarət) |
| `or_tautology` | `Xətai' OR '1'='1` | **3 sətir: bütün filiallar** | 0 sətir |
| `comment_tautology` | `Xətai' OR '1'='1' --` | **3 sətir: bütün filiallar** | 0 sətir |
| `union_leak` | `Xətai' UNION ALL SELECT 999, 'HACKED', 0, CAST(0 AS DECIMAL(14, 2)) --` | **2 sətir: Xətai + saxta sətir `HACKED`** | 0 sətir |
| `blind_false` | `Xətai' AND 1=0 --` | 0 sətir (şərt yalandır — başqa cür də ola bilərdi) | 0 sətir (sadəcə belə filial yoxdur) |
| `stacked_drop` | `Xətai'; DROP TABLE dim_branch; --` | **1 sətir: Xətai, və `dim_branch` cədvəli SİLİNDİ** | 0 sətir, cədvəl sağ qaldı |

Xülasə: **5 hücumdan 5-i unsafe versiyada işlədi, 5-i də parametrli versiyada bloklandı**
(`results/injection.json`: `attacks_total: 5, attacks_worked_on_unsafe: 5,
attacks_blocked_by_safe: 5, test_db_deleted: true`). Xüsusilə `stacked_drop` göstərir ki,
DuckDB `exec_driver_sql`-də bir sətirdə bir neçə ifadəni icra edir və birləşdirilmiş SQL
yalnız məlumat oxumaqla qalmır, sxemi də məhv edə bilir. Hər iki versiya üçün eyni
payload-lar verilir; safe versiyada `UNION`, `--`, `DROP` sadəcə axtarılan mətnin bir
hissəsi kimi bağlanır və heç bir filial adı ilə uyğunlaşmır.

---

## 7. Yekun yoxlamalar (`src/checks.py`)

`results/checks.txt` / `results/checks.json`: **87/87 yoxlama keçdi**. Yoxlama qrupları:

- **1. Sətir sayları:** 332 / 3 / 300 / 842 / 25 000.
- **2. Ölçülər:** `dim_date` 2026-01-01..2026-11-28, 332 unikal gün, `date_key` formatı,
  `day` düzgünlüyü; filial adları; `dim_item` 300 unikal `item_id`, kateqoriya/qiymət.
- **3. SCD2:** hər `person_id` üçün dəqiq 1 cari versiya; 800 unikal şəxs; 800 cari sətir;
  `valid_from < valid_to`; üst-üstə düşən aralıq yoxdur; ardıcıl versiyalar arasında
  boşluq yoxdur; ilk versiyalar 2026-01-01-dən başlayır və xam `people` ilə eynidir; cari
  vəziyyət = xam `people` + 42 dəyişiklik; `valid_from > 2026-01-01` olan 42 versiya
  dəyişikliklərin güzgüsüdür; no-op-lar üçün versiya yaradılmayıb; sentinel tarixi
  `9999-12-31` yalnız cari versiyalarda; 758×1 + 42×2 versiya bölgüsü.
- **4. Fakt:** 25 000 hadisə / 25 000 unikal `event_id`; bilet 62 322; gəlir xam CSV-dən
  pandas hesabı ilə eyni; `date_key` 20260101..20261128; 300 film, 3 filial; FK yetimləri
  0; point-in-time pozulması 0; `unit_price = dim_item.price` və
  `revenue = quantity × price`; hər hadisə üçün tarixdə dəqiq 1 versiya; filial üzrə say
  xam CSV ilə eyni (8 428 / 8 225 / 8 347); dəyişmiş şəxslərin 892 əvvəlki + 436 sonrakı
  hadisəsi və qalan 23 672 hadisə düzgün versiyalara bağlanıb.
- **5. Sorğu invariantları:** 5a 33 sətir, aylıq cəmlər birbaşa fakt aqreqasiyası ilə
  eyni; 5b 33 sətir, hər ay [1,2,3], top-3 pandas sıralaması ilə eyni, RANK variantı ilə
  eyni; 5c 33 sətir, yalnız yanvarda 3 NULL, düstur və `prev_revenue` uyğun; 5d all-time
  0 sətir, `:since` pəncərəsində 8 sətir (siyahı birbaşa faktla hesablanmış siyahı ilə
  eyni); 5e 3 sətir, cəmlər 25 000 / 1 278 916.83, fərqlərin cəmi 0, 3 filialda da fərq
  sıfırdan fərqli, `diff = scd2 − scd1`; q4: 2 sətir, `person_id = 5`, 1 cari versiya,
  kəsilməz aralıqlar `[2026-01-01, 2026-07-01) → [2026-07-01, 9999-12-31)`.
- **6. Artefaktlar:** bütün JSON/MD faylları mövcuddur; injection 5/5/5 və test bazası
  silinib; explain_index ən yavaş təhvil sorğusunu seçib və before/after faylları var.

`python run_all.py` 8 addımı ardıcıl işlədir: `validate_raw → load_dims → scd2 →
load_fact → run_queries → explain_index → injection → checks`. Son işləmə:
**ALL STEPS OK — 8/8, 31.39 s** (`results/run_all.log`, `results/run_all_summary.json`).

---

## 8. Maraqlı sual: eyni hesabat SCD1 və SCD2 ilə niyə fərqli rəqəm verir və hansı rəhbər üçün hansı düzgündür?

**Niyə fərqlənir.** SCD1 atributu yerində yeniləyir: tamaşaçı filialını dəyişəndə köhnə
filial məlumatı itir, bütün keçmiş satışlar avtomatik olaraq **yeni (cari)** filialın
hesabına yazılır. SCD2 isə hər versiyanı `[valid_from, valid_to)` aralığı ilə saxlayır və
fakt (`fact_event.person_key`) hadisə tarixində etibarlı olan versiyaya bağlanır; yəni
keçmiş satış "o vaxt hansı filialda idisə" orada qalır. Bu datada 42 tamaşaçı filial
dəyişdiyi üçün onların dəyişiklikdən əvvəlki 892 satışı (47 216.30 AZN) SCD2-də köhnə
filialda, SCD1-də isə yeni filialda görünür. Ümumi gəlir dəyişmir (1 278 916.83 AZN),
dəyişən yalnız filiallar arası bölgüdür: Nərimanov +8 070.10 AZN (+1.98%), Nəsimi
−778.33 AZN (−0.18%), Xətai −7 291.77 AZN (−1.70%).

**Hansı rəhbər üçün hansı düzgündür.**

- **Filial rəhbəri / region direktoru, keçmiş dövrün nəticəsini qiymətləndirən, tarixi
  hesabat aparan** — **SCD2** düzgündür: "2026-cı ilin yanvar–iyun aylarında Nəsimi
  filialı nə qədər gəlir gətirdi?" sualına SCD2 faktiki satışın baş verdiyi filialı
  qaytarır. SCD1 ilə keçmiş rəqəmlər geriyə dönük dəyişir və məsuliyyət yanlış filiala
  yazılır; iki dövrü müqayisə etmək olmur.
- **Cari müştəri bazası / CRM və marketinq rəhbəri, hazırkı portfeli idarə edən** —
  **SCD1** (və ya ekvivalent olaraq cari versiya üzrə hesabat) düzgündür: "bu gün hansı
  filialın müştəriləri nə qədər gəlir gətirir, müştəri filial dəyişəndə portfeli kim
  qazanır?" sualı üçün cari mənsubiyyət lazımdır. SCD1 sadədir və cari vəziyyəti dəqiq
  göstərir, amma tarixi müqayisə üçün yaramır.

Qısası: **keçmiş haqqında hesabat → SCD2; cari vəziyyət / müştəri portfeli → SCD1.**
Düzgün dizayn ikisini də saxlamaqdır (bizim bazada SCD2 cədvəli həm tarixi, həm də
`is_current` cari vəziyyəti eyni vaxtda təqdim edir).

---

## 9. Məsləhətlər (tips): nə sınadım və nə öyrəndim

| Tip | Harada istifadə olundu | Nə öyrəndim (bir cümlə) |
|---|---|---|
| **Mermaid `erDiagram`** | `schema.mmd`, `schema.png`, `tools/make_schema_images.py` | Sxemi kod kimi Git-də saxlamaq əl şəklindən fərqli olaraq versiyalaşdırılan və dərhal render olunan mənbə verir. |
| **`range()` ilə `dim_date`** | `src/load_dims.py` (`INSERT … SELECT FROM range(:start, :end, INTERVAL 1 DAY)`) | Bir `INSERT … SELECT` ilə 332 günü Python dövrü olmadan birdən yaratmaq mümkündür — kod həm qısa, həm sürətli oldu. |
| **`QUALIFY`** | `queries/q5b_top3_items_monthly.sql`, `q5b_rank_alternative.sql` | Pəncərə funksiyasının nəticəsini alt sorğu və ya xarici `WHERE` olmadan birbaşa süzmək sorğunu oxunaqlı edir. |
| **Vaxt ölçmə** | `src/run_queries.py`, `src/explain_index.py` (3 və 7 ölçmə medianı, `EXPLAIN (ANALYZE, FORMAT JSON)`) | Tək ölçməyə güvənməmək lazımdır: median və plan CPU time birlikdə göstərdi ki, kiçik bazada "sürətlənmə" indeksdən deyil, soba istiləşməsindən ola bilər. |

Əlavə olaraq `sqlfluff` sınanmadı (mühitdə quraşdırılmayıb); sorğuların üslubu əl ilə
vahid formatda saxlanılıb.

---

## 10. Ekran görüntüləri

`tools/make_screenshots.py` real çıxışlardan (`results/run_all.log`, `results/*.csv`,
`git log/status`) terminal görüntüləri hazırlayır. Hər PNG-nin əvvəlində real `whoami`,
cari `date` və `student_id=M2026201145 generator_id=2026201145` sətirləri var; hər PNG-nin
yanında eyni məzmunun `.txt` faylı saxlanılır.

| Fayl | Nə göstərir |
|---|---|
| `screenshots/01_generator_validation.png` | Xam profil + 47/47 keyfiyyət yoxlaması, domen/filiallar |
| `screenshots/02_load_dims.png` | Sxem (8 DDL), ölçülərin yüklənməsi, sətir sayları |
| `screenshots/03_scd2.png` | `changes` → SCD2, 45 → 42 + 3 no-op, 800 → 842 |
| `screenshots/04_queries_a_d.png` | 5a–5e nəticələrinin ilk sətirləri, median vaxtlar |
| `screenshots/05_scd2_vs_scd1.png` | 5e tam cədvəl, SCD2 − SCD1 fərqi |
| `screenshots/06_explain_index.png` | 5f: `EXPLAIN ANALYZE` əvvəl/sonra, operatorlar, 6 indeks |
| `screenshots/07_sql_injection.png` | 6: unsafe 5/5 işləyir, safe 5/5 bloklayır, `HACKED`, `DROP TABLE` |
| `screenshots/08_checks.png` | 87/87 tamlıq yoxlaması |
| `screenshots/09_git_log.png` | Git tarixçəsi, `data/raw` və `data/db`-nin izlənmədiyi |

---

## 11. Reproduksiya

```powershell
# 1) Xam data (yoxdursa, run_all özü də çağırır) — ID-nin rəqəm hissəsi ilə
python gen_w3.py 2026201145        # faylları data/raw daxilində yaradır

# 2) Asılılıqlar
python -m pip install -r requirements.txt

# 3) Tam yenidənqurma (8 addım + 87 yoxlama)
python run_all.py

# 4) Ekran görüntülərini yenilə
python tools\make_screenshots.py
```

---

## 12. AI istifadəsi və şəffaflıq

Ətraflı: [`AI_USAGE.md`](AI_USAGE.md). Qısaca: kod və mətnlərin hazırlanmasında AI
kömyindən istifadə olunub, bütün rəqəmlər `python run_all.py` ilə real generasiya olunmuş
datadan alınıb, heç bir rəqəm əl ilə yazılmayıb. `screenshots/*.png` real çıxışların
renderidir; `schema_hand.png` isə kağız foto deyil, əl yazısı üslubunda rəqəmsal renderdir
(yuxarıdakı şəffaflıq qeydi). Müdafiəyə hazırlıq sualları `AI_USAGE.md`-dədir.
