# Həftə 3 — Fərdi tapşırıq: Ulduz sxemi və analitik SQL

**Tələbə:** Ömər Əfəndi  
**Tələbə ID:** M2026201145 (generator üçün rəqəm hissəsi: `2026201145`)  
**Qrup:** M656a  
**GitHub:** <https://github.com/Omar44413/de-w3-M2026201145>  
**Domen:** kinoteatr (tamaşaçı, film, bilet satışı) · **Filiallar:** Xətai, Nəsimi, Nərimanov

Bu repo Data Mühəndisliyi fənninin 3-cü həftə fərdi tapşırığının tam icrasıdır:
DuckDB üzərində ulduz sxemi (`schema.sql`), Python + SQLAlchemy ilə parametrli yükləmə,
`dim_person` üçün SCD Tip 2, 5(a)–5(f) analitik SQL sorğuları, `EXPLAIN ANALYZE` ilə
indeksdən əvvəl/sonra müqayisəsi, lokal test bazasında SQL injection nümayişi və 87
avtomatik tamlıq yoxlaması.

## Qısa nəticələr

| Göstərici | Nəticə |
|---|---:|
| Xam sətirlər (people / items / events / changes) | 800 / 300 / 25 000 / 45 |
| Cədvəllər: `dim_date` / `dim_branch` / `dim_item` / `dim_person` / `fact_event` | 332 / 3 / 300 / 842 / 25 000 |
| Bilet satışı (`SUM(quantity)`) | 62 322 |
| Ümumi gəlir (`SUM(revenue)`) | **1 278 916.83 AZN** |
| SCD2: `changes` 45 → tətbiq 42, no-op 3 (564, 642, 713) | `dim_person` 800 → 842 |
| Ən çox dəyişən şəxs (q4) | `person_id = 5`, 2 versiya (42 nəfərlə bərabər) |
| 5(e) SCD2 − SCD1 | Nərimanov +8 070.10 AZN (+1.98%), Nəsimi −778.33 (−0.18%), Xətai −7 291.77 (−1.70%) |
| 5(d) heç vaxt istifadə olunmayan filmlər | 0 (300/300 film satılıb); son 14 gündə — 8 film |
| 5(f) ən yavaş sorğu | `q5b_top3_items_monthly`: 0.017168 → 0.015461 s, plan dəyişmədi (`SEQ_SCAN`×3) |
| SQL injection | unsafe 5/5 işlədi, parametrli sorğu 5/5 bloklandı |
| Yoxlamalar | validasiya 47/47, tamlıq 87/87, `run_all.py` 8/8 addım |

> Bütün rəqəmlər real generasiya olunmuş datadan `python run_all.py` ilə alınıb.
> Xam CSV-lər və `.duckdb` faylı repoya yüklənmir (`.gitignore`); onlar generator və
> pipeline ilə bərpa olunur.

## Repo strukturu

```
de-w3-M2026201145/
├── gen_w3.py                    # müəllimin verdiyi generator (dəyişdirilməyib)
├── run_all.py                   # 8 addımlı tam yenidənqurma
├── schema.sql                   # ulduz sxemi DDL (DuckDB): PK, FK, NOT NULL, CHECK
├── schema.mmd                   # eyni sxem Mermaid erDiagram ilə
├── schema.png                   # Mermaid diaqramının renderi
├── schema_hand.png              # əl yazısı üslubunda sxem (rəqəmsal render — aşağıya bax)
├── queries/
│   ├── q4_scd2_most_changed_person.sql
│   ├── q5a_branch_monthly.sql
│   ├── q5b_top3_items_monthly.sql
│   ├── q5b_rank_alternative.sql          # RANK ilə müqayisə variantı
│   ├── q5c_branch_monthly_growth.sql
│   ├── q5d_unused_items.sql
│   ├── q5d_unused_items_since.sql        # :since parametrli əlavə kəsim
│   ├── q5e_scd2_vs_scd1_branch_revenue.sql
│   └── q5f_indexes.sql                   # 6 indeks (5f müqayisəsi üçün)
├── src/
│   ├── config.py                # yollar, ID, sabitlər, QUERY_ALTERNATIVES
│   ├── db.py                    # DuckDB + SQLAlchemy köməkçiləri, xam data bootstrap
│   ├── outputs.py               # nəticələrin CSV / MD / JSON yazılması
│   ├── validate_raw.py          # 1. Xam datanın profili + 47 yoxlama
│   ├── load_dims.py             # 2. Sxem (DDL) + dim_date/branch/item/person
│   ├── scd2.py                  # 3. changes → dim_person SCD Tip 2 + q4
│   ├── load_fact.py             # 4. fact_event set-based + point-in-time + benchmark
│   ├── run_queries.py           # 5. 5a–5e sorğuları (bağlı parametrlər, median vaxt)
│   ├── explain_index.py         # 6. 5f: EXPLAIN ANALYZE əvvəl/sonra + yan təcrübə
│   ├── injection.py             # 7. 6) SQL injection (unsafe vs safe), lokal test DB
│   └── checks.py                # 8. 87 tamlıq / invariant yoxlaması
├── tools/
│   ├── make_schema_images.py    # schema.png və schema_hand.png
│   └── make_screenshots.py      # real çıxışlardan terminal görüntüləri
├── results/                     # bütün JSON / CSV / MD / TXT nəticələr, run_all.log
├── screenshots/                 # 9 PNG + yanında .txt (whoami + date + ID)
├── REPORT.md                    # tam hesabat: domen, sxem, yükləmə, SCD2, SQL, nəticələr
├── DECISIONS.md                 # 8 qərar: kontekst, alternativ, səbəb, nəticə
├── AI_USAGE.md                  # AI-in harada istifadəsi, şəffaflıq, müdafiə sualları
├── requirements.txt
└── .gitignore                   # data/raw/*, data/db/*, *.duckdb
```

## Necə təkrar yaratmaq olar

```powershell
# 1) Asılılıqlar (Python 3.12)
python -m pip install -r requirements.txt

# 2) Xam data (yoxdursa, ilk addım özü də yaradır): gen_w3.py ID-nin rəqəm hissəsi ilə
python gen_w3.py 2026201145     # faylları cari qovluqda yaradır → data/raw/ altına köçürün
                                # (və ya sadəcə run_all.py-ı işlədin, özü data/raw-da çağırır)

# 3) Tam yenidənqurma: sxem + yükləmə + SCD2 + fakt + sorğular + explain + injection + checks
python run_all.py

# 4) Ekran görüntülərini yenilə
python tools\make_screenshots.py
```

`run_all.py` əvvəlcə `data/db/w3_2026201145.duckdb`-ni silib yenidən yaradır, `data/raw/`
faylları yoxdursa `gen_w3.py 2026201145`-i `data/raw/` daxilində işlədir. Bütün çıxış
`results/run_all.log` və `results/run_all_summary.json`-a yazılır.

## Metodologiya (qısa)

1. **Validasiya** (`validate_raw.py`): 4 xam CSV profillənir; boş xana, təkrar, açar
   unikallığı, kənar filial/plan/kateqoriya, `quantity` 1–4, tarix aralığı, no-op
   dəyişikliklər — 47 yoxlama, hamısı keçir.
2. **Sxem və ölçülər** (`schema.sql`, `load_dims.py`): 5 cədvəllik ulduz sxemi; surroqat
   açarlar (`seq_branch_key`, `seq_item_key`, `seq_person_key`); `dim_date` `range()` ilə
   2026-01-01..2026-11-28 (332 gün), `date_key = YYYYMMDD`.
3. **SCD2** (`scd2.py`): `changes` xronoloji sıra ilə; no-op buraxılır (3); köhnə versiya
   bağlanır (`valid_to = changed_at`), yeni versiya açılır (`valid_to = 9999-12-31`);
   aralıq `[valid_from, valid_to)`; 800 → 842.
4. **Fakt** (`load_fact.py`): set-based `INSERT … SELECT` + point-in-time join
   (`event_date >= valid_from AND event_date < valid_to`), `unit_price = dim_item.price`,
   `revenue = quantity × unit_price`; 2 000 sətirdə set-based `executemany`-dən 23.54×
   sürətli.
5. **Sorğular** (`queries/`, `run_queries.py`): 5(a) CTE ilə aylıq hadisə/gəlir; 5(b)
   `DENSE_RANK` + `QUALIFY` top-3; 5(c) `LAG` ilə artım %; 5(d) anti-join; 5(e) SCD2 vs
   SCD1; hamısı bağlı parametrlərlə (`:year`, `:top_n`, `:since`).
6. **5(f)** (`explain_index.py`): ən yavaş təhvil sorğusu `q5b_top3_items_monthly`;
   `EXPLAIN ANALYZE` əvvəl/sonra, 6 indeks; plan dəyişmədi (bir row group), səbəb və yan
   təcrübə hesabatda.
7. **SQL injection** (`injection.py`): `f-string` + `exec_driver_sql` (unsafe) vs
   `text()` + `:branch_name` (safe); 5 payload, lokal birdəfəlik test DB, sonda silinir.
8. **Yoxlamalar** (`checks.py`): 87 yoxlama — sətir sayları, SCD2 invariantları, fakt
   düzgünlüyü, sorğu nəticələri, artefaktlar.

## Sənədlər

- [`REPORT.md`](REPORT.md) — tam hesabat: domen, sxem, yükləmə, SCD2, hər sorğunun SQL-i
  və ilk sətirləri, 5(f) nəticələri, injection, SCD1 vs SCD2 sualına cavab, məsləhətlər.
- [`DECISIONS.md`](DECISIONS.md) — 8 qərar (dənəvərlik, surroqat açar, SCD Tip 2,
  `DENSE_RANK`, indeks strategiyası, DuckDB, 5(d) kəsimi, iki "filial" anlayışı).
- [`AI_USAGE.md`](AI_USAGE.md) — AI istifadəsi, şəffaflıq qeydləri, müdafiə sualları.
- [`results/`](results/) — bütün maşın-oxunaqlı nəticələr (`checks.json`, `explain_index.json`,
  `injection.json`, `scd2.json`, `query_timings.json`, `run_all.log` və s.).
- [`screenshots/`](screenshots/) — 9 ekran görüntüsü; hər birində `whoami`, `date`,
  `student_id=M2026201145`.

## Şəffaflıq qeydləri

- **`schema_hand.png`** kağızda əl ilə çəkilmiş sxemin fotoşəkli deyil: mühitdə kamera
  olmadığı üçün `tools/make_schema_images.py` onu əl yazısı üslubunda rəqəmsal render kimi
  hazırlayır (küncdə "Ömər Əfəndi · M2026201145 · 19.12.2026"). Müəllim real foto tələb
  edirsə, faylı real çəkilmiş foto ilə əvəz etmək lazımdır; sxemin məzmunu eynidir.
- **`screenshots/*.png`** real terminal çıxışlarının renderidir (`make_screenshots.py`);
  hər PNG-nin yanında eyni mətnin `.txt` faylı var.
- **Xam data və baza repoya daxil deyil** — `.gitignore` ilə istisna olunub; `run_all.py`
  onları sıfırdan bərpa edir.
