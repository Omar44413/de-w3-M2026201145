# AI istifadəsi — AI_USAGE

## Alət və model

- **Alət:** OpenCode desktop agent
- **Model:** DeepSeek V4.1 Flash Free
- **Tarix:** 2026-12-19
- **İstifadə forması:** kod generasiyası, sorğuların yazılması və yoxlanması, hesabat
  mətninin ilk variantı, nəticələrin şərhi və çarpaz yoxlanması.

## Harada istifadə olunub

1. `schema.sql`, `schema.mmd` — ulduz sxeminin DDL-i və Mermaid `erDiagram`-ı.
2. `src/` modulları — xam datanın validasiyası (`validate_raw.py`), ölçülərin və faktın
   yüklənməsi (`load_dims.py`, `load_fact.py`), SCD2 (`scd2.py`), sorğuların icrası və
   vaxt ölçmə (`run_queries.py`), `EXPLAIN ANALYZE` müqayisəsi (`explain_index.py`),
   SQL injection nümayişi (`injection.py`), yekun yoxlamalar (`checks.py`), `run_all.py`.
3. `queries/*.sql` — q4 və 5(a)–5(f) sorğuları, `q5b_rank_alternative.sql` müqayisə
   variantı, `q5d_unused_items_since.sql` əlavə kəsim.
4. `tools/make_schema_images.py` — sxem diaqramlarının (Mermaid render və əl yazısı
   üslubunda `schema_hand.png`) çəkilməsi.
5. `tools/make_screenshots.py` — real çıxışlardan terminal görüntülərinin hazırlanması.
6. `REPORT.md`, `DECISIONS.md`, `README.md` mətnlərinin ilk variantı və rəqəmlərin
   `results/` faylları ilə tutuşdurulması.

## Nəyi AI etməyib

- Bütün data `python gen_w3.py 2026201145` ilə **real olaraq** yaradılıb; domen (`kinoteatr`),
  filiallar (Nərimanov, Nəsimi, Xətai) və bütün sətirlər generatorun nəticəsidir.
- Bütün rəqəmlər `python run_all.py` çıxışından (`results/*.json`, `*.csv`, `*.txt`)
  götürülüb; heç bir rəqəm əl ilə yazılmayıb və ya uydurulmayıb.
- Xam CSV-lər (`data/raw/`) və baza faylı (`data/db/*.duckdb`) repoya əlavə olunmayıb.
- `run_all.py` və `checks.py` 87 yoxlamanı real bazada işlədib; hamısı keçib.

## Yoxlama nəticələri

| Yoxlama | Nəticə |
|---|---|
| `python run_all.py` | exit code 0, 8/8 addım, 31.39 s |
| Xam validasiya | 47/47 |
| `checks.py` tamlıq yoxlamaları | 87/87 |
| Sətir sayları | 332 / 3 / 300 / 842 / 25 000 |
| Gəlir: DuckDB vs pandas (xam CSV-dən) | 1 278 916.83 AZN, fərq 0.00 |
| Bilet: DuckDB vs pandas | 62 322, fərq 0 |
| Point-in-time pozulması / yetim FK | 0 / 0 |
| Hər hadisə üçün versiya sayı | 1 (25 000/25 000) |
| SCD2 cari vəziyyət = xam people + 42 dəyişiklik | uyğundur |
| 5(e) SCD2 vs SCD1 cəmi | 1 278 916.83 = 1 278 916.83; fərqlərin cəmi 0.00 |
| Injection | unsafe 5/5 işlədi, safe 5/5 bloklandı, test bazası silindi |

## Məhdudiyyətlər və şəffaflıq

- **`schema_hand.png` real foto deyil.** Tapşırıq sxemin kağızda əl ilə çəkilib şəklə
  çəkilməsini tələb edir; mühitdə kamera/kağız olmadığı üçün `schema_hand.png` Pillow ilə
  əl yazısı şriftlərində (`segoepr.ttf`, `Inkfree.ttf`; Ə/ə üçün `segoeuii.ttf`) rəqəmsal
  render kimi hazırlanıb (küncdə "Ömər Əfəndi · M2026201145 · 19.12.2026"). Bu, `REPORT.md`
  və README-də açıq yazılıb. Müəllim real foto tələb edirsə, `schema_hand.png`-ni kağıza
  çəkilib telefonla çəkilmiş foto ilə əvəz etmək lazımdır — sxemin məzmunu dəyişmir.
- **`screenshots/*.png` GUI-dən "screenshot" deyil**, real terminal çıxışlarının
  (`results/run_all.log`, `results/*.csv`, `git log/status`) `tools/make_screenshots.py`
  ilə renderidir; hər birinin əvvəlində real `whoami`, cari `date` və
  `student_id=M2026201145` var, yanında eyni mətnin `.txt` faylı saxlanılır.
- **5(f)-də nəticə mənfi çıxıb:** 6 indeks `q5b_top3_items_monthly`-nin planını dəyişmədi
  (`SEQ_SCAN` qalır; median 0.017168 → 0.015461 s — soba istiləşməsi həddindədir). Bu
  gizlədilməyib; səbəbi (25 000 sətir = 1 row group) və indeksin işlədiyi yan təcrübə
  (9.6 mln sətir, Index Scan, ×7.72) `REPORT.md`-də göstərilib.
- **Sual-cavab hissəsi** (SCD1 vs SCD2 hansı rəhbər üçün) `REPORT.md` bölmə 8-də real
  rəqəmlərlə izah olunub.
- `sqlfluff` sınanmayıb (mühitdə quraşdırılmayıb); digər 4 məsləhət (Mermaid, `range()`,
  `QUALIFY`, vaxt ölçmə) tətbiq olunub.

## Müdafiəyə hazırlıq sualları

Müdafiədə aşağıdakıları izah etməyə hazır olmalıyam:

1. Niyə bir `fact_event` sətri = bir satış hadisəsi, bir bilet deyil? (`quantity` ölçüsü,
   `events` sayı, `SUM(quantity)` bilet sayı.)
2. Niyə `dim_person`-da surroqat `person_key` lazımdır, `person_id` niyə kifayət etmir?
3. SCD2-də niyə `[valid_from, valid_to)` yarım-açıq aralıq və `9999-12-31` sentinəli?
4. No-op dəyişiklik nədir və niyə 3 sətir (564, 642, 713) buraxıldı?
5. 5(b)-də niyə `DENSE_RANK`, `RANK` yox? Bu datada ikisi niyə eyni nəticə verdi?
6. 5(d) niyə 0 sətir qaytarır və `:since` kəsimi nə göstərir?
7. 5(e)-də fərq hansı 42 tamaşaçının hansı satışlarından yaranır və niyə cəm dəyişmir?
8. 5(f)-də niyə indekslər planı dəyişmədi və hansı şəraitdə DuckDB indeksi işlədir?
9. 5(a)-dakı filial ilə 5(e)-dəki filial nə ilə fərqlənir? (`fact_event.branch_key` =
   satış filialı; `dim_person.branch_key` = tamaşaçının üzvülük filialı.)
10. SQL injection nümunəsində `UNION ALL`, `--` və `DROP TABLE` payload-ları nə edir;
    `text()` + `:param` niyə bunların hamısını bloklayır?
11. SCD1 və SCD2-dən hansı rəhbər (filial direktoru vs CRM/marketinq) hansını istifadə
    etməlidir və niyə?
12. `dim_date` niyə `range()` ilə yaradıldı və `date_key` niyə `YYYYMMDD`-dir?
