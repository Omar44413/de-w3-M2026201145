# Qərar jurnalı — DECISIONS

Bu faylda hər qərarın konteksti, seçilmiş yol, rədd edilən alternativ və səbəbi yazılıb.
Rəqəmlər `python run_all.py` çıxışından və `results/` fayllarından götürülüb.

---

## Qərar 1 — Faktın dənəvərliyi: bir sətir = bir bilet satışı hadisəsi

**Kontekst:** Xam `events` faylı 25 000 sətirdən ibarətdir; hər sətirdə `event_id`,
`person_id`, `item_id`, `branch`, `event_date` və `quantity` (1–4) var.  
**Qərar:** `fact_event`-in dənəvərliyi — **bir sətir = bir satış hadisəsi** (bir tarixdə,
bir tamaşaçının bir filialda bir filmə aldığı `quantity` bilet); `event_id` açar,
`quantity` ölçü, `unit_price = dim_item.price`, `revenue = quantity × unit_price`.  
**Rədd edilən alternativ:** Bir sətir = bir bilet (hər sətri `quantity` qədər partlatmaq,
62 322 sətir) və ya bir sətir = gün × filial × film aqreqatı.  
**Səbəb:** Xam faylın təbii dənəvərliyi satış hadisəsidir və `event_id` unikaldır; partlatma
süni_ID_ yaradar və 62 322 əvəzinə 25 000 hadisə sayını itirərdi (5a-daki `events` metriki
məhz hadisə sayıdır). Aqreqasiya isə ən xırda səviyyəni (tamaşaçı, tarix) itirərdi və
gələcəkdə başqa kəsimlərə (plan, SCD versiyası) imkan verməzdi. `quantity` ölçü kimi
saxlanmaqla həm hadisə sayı, həm bilet sayı (`SUM(quantity) = 62 322`) eyni sətirdən
hesablanır.  
**Nəticə:** 25 000 sətir, 62 322 bilet, 1 278 916.83 AZN; hər hadisə tarixində bir
`dim_person` versiyasına bağlanır (`each_event_one_version: true`).

---

## Qərar 2 — Surroqat açarlar (əvəzinə təbii açarlar) və `date_key`

**Kontekst:** Ölçülərdə həm təbii açarlar (`person_id`, `item_id`, `branch_name`), həm də
onlara istinad edən fakt var; `dim_person` isə SCD2 olduğu üçün eyni `person_id`-nin bir neçə
sətri olur.  
**Qərar:** Bütün ölçülərdə **surroqat açar**: `dim_branch.branch_key`, `dim_item.item_key`,
`dim_person.person_key` — `seq_branch_key`, `seq_item_key`, `seq_person_key` ardıcıllıqları
ilə (`DEFAULT nextval(...)`); `fact_event` yalnız bu açarlarla əlaqə qurur. `dim_date`-də
isə `date_key = YYYYMMDD` (ağıllı açar) saxlanılıb və `full_date DATE UNIQUE NOT NULL` ayrıca
sütundur.  
**Rədd edilən alternativ:** Faktı təbii açarlarla birləşdirmək (`person_id`, `item_id`,
`branch_name`), xüsusən `fact_event`-də `person_id`-ni birbaşa saxlamaq.  
**Səbəb:** SCD2-də `person_id` unikal deyil (42 nəfərdə 2 sətir); fakt `person_id`-yə
bağlansa, point-in-time versiyanı ayırmaq üçün tarix aralığı ilə əlavə şərt lazım olardı və
hər zaman bir versiyaya dəqiq bağlanma zəmanəti olmazdı. Surroqat `person_key` faktın
doğulduğu anda konkret versiyanı bir qiymətlə müəyyən edir. `branch_key`/`item_key` isə
mətn dəyişsə də tarixi bağı pozmur, indeksləri kiçik tam ədəd üzərində saxlayır.
`dim_date.date_key` üçün ağıllı açar YYYYMMDD insan üçün oxunaqlıdır və tarix sırasını
saxlayır; `range()` ilə yaradılarkən birbaşa `strftime(d, '%Y%m%d')`-dən alınır.  
**Nəticə:** `fact_event.person_key` 842 versiyadan birinə işarə edir; 5(e)-də SCD2 vs SCD1
fərqini yalnız `person_key` / `is_current` ilə hesablamaq mümkün oldu.

---

## Qərar 3 — SCD Tip 2 (SCD1 əvəzinə) və yarım-açıq aralıq `[valid_from, valid_to)`

**Kontekst:** `changes` faylı 45 sətirdir: 42 real dəyişiklik (25 yalnız filial, 3 yalnız
plan, 14 hər ikisi), 3 no-op (person_id 564, 642, 713). Tamaşaçının filialı/planı dəyişəndə
keçmiş satışların hansı filiala aid olması sualı yaranır.  
**Qərar:** `dim_person` **SCD Tip 2** kimi: hər versiyanın `valid_from`, `valid_to`,
`is_current` sütunları; aralıq yarım-açıq `[valid_from, valid_to)`; cari versiyada
`valid_to = DATE '9999-12-31'` (sentinəl); cari = TRUE ↔ sentinəl `CHECK` ilə bağlanır;
`UNIQUE (person_id, valid_from)`. Dəyişikliklər `(changed_at, person_id)` sırası ilə
tətbiq olunur; no-op buraxılır; eyni günə düşən dəyişiklik versiyanı yerində yeniləyir;
əks halda köhnə versiya bağlanır (`valid_to = changed_at`, `is_current = FALSE`) və yeni
versiya açılır.  
**Rədd edilən alternativ:** **SCD Tip 1** (atributu yerində yeniləmək: `UPDATE dim_person
SET branch_key = ...`).  
**Səbəb:** SCD1 keçmişi silir: filialı dəyişmiş 42 tamaşaçının dəyişiklikdən əvvəlki 892
satışı (47 216.30 AZN) avtomatik olaraq yeni filiala keçər və tarixi hesabat geriyə dönük
dəyişərdi (Nərimanov +8 070.10 AZN, Nəsimi −778.33, Xətai −7 291.77). SCD2 hər satışı
həmin tarixdəki versiyaya bağlayır və eyni cədvəldən həm tarixi (bütün versiyalar), həm də
cari (`is_current`) vəziyyəti verməyə imkan yaradır. Yarım-açıq aralıq `[valid_from,
valid_to)` seçilib ki, dəyişiklik günü iki versiyaya eyni vaxtda düşməsin (sərhəd hadisəsi
yeni versiyaya aid olsun); sentinəl tarix `NULL` əvəzinə `CHECK`-i sadə və `JOIN`-i
`BETWEEN`-siz edir.  
**Nəticə:** `dim_person` 800 → 842 sətir (758 nəfər 1 versiya, 42 nəfər 2 versiya); cari
versiyaların sayı 800; q4 `person_id = 5`-i göstərir (2 versiya, 42 nəfərlə bərabər,
tie-break ən kiçik ID); 5(e)-də SCD2 və SCD1 rəqəmləri fərqlənir, ümumi cəm dəyişmir.

---

## Qərar 4 — 5(b)-də `DENSE_RANK` + `QUALIFY` (`RANK` əvəzinə)

**Kontekst:** Hər ay üçün gəlirə görə top-3 film çıxarmaq lazımdır; eyni gəlirli filmlər
ola bilər.  
**Qərar:** `DENSE_RANK() OVER (PARTITION BY year, month ORDER BY revenue DESC)` və
`QUALIFY ... <= :top_n` (`:top_n = 3`); göstərmə sırası üçün `item_id` tie-breaker.
Alternativ `RANK` variantı müqayisə üçün ayrıca faylda saxlanılıb
(`queries/q5b_rank_alternative.sql`).  
**Rədd edilən alternativ:** `RANK()` (və ya `ROW_NUMBER()`).  
**Səbəb:** `RANK` bərabər gəlirlərə eyni yeri verir və növbəti yeri atlayır — 3-cü yerdə iki
film olarsa, `RANK <= 3` hər ikisini (3, 3) saxlayır və nəticə 3 yox, 4 film olur; hansının
"top-3"ə düşdüyünü seçmək subyektiv olur. `DENSE_RANK` yer atlamır: "top-3 dərəcə" dəqiq
3 fərqli gəlir səviyyəsi deməkdir. `ROW_NUMBER` isə bərabərliyi özbaşına (fiziki sıraya
görə) kəsir və nəticə təkrar oluna bilməz. `QUALIFY` pəncərə funksiyasının nəticəsini alt
sorğusuz süzməyə imkan verir.  
**Nəticə:** 11 ay × 3 = 33 sətir. Bu datada `RANK` variantı da eyni 33 sətri və eyni
dərəcələri verir, çünki bərabər gəlirlər (18 qrup) top-3 sərhəddindən aşağıdadır; seçim
ümumi halda düzgünlüyü təmin etmək üçündür.

---

## Qərar 5 — 5(f): indeksləri `schema.sql`-dən kənar saxlamaq və nəticəni dürüst təqdim etmək

**Kontekst:** 5(f) tapşırığı ən yavaş sorğu üçün indeksdən əvvəl və sonra `EXPLAIN ANALYZE`
tələb edir. Ən yavaş təhvil sorğusu `q5b_top3_items_monthly`-dir (median 0.016885 s;
müqayisə variantı `q5b_rank_alternative` 0.017672 s seçimdən çıxarılır, çünki təhvil sorğusu
deyil).  
**Qərar:** `schema.sql`-də indeks yoxdur; 6 indeks `queries/q5f_indexes.sql` ilə ayrıca
yaradılır (4-ü `fact_event` FK sütunlarına, `dim_date(year, month)`,
`dim_person(person_id, is_current)`), ölçmə 7 dəfə təkrarlanır, nəticə olduğu kimi yazılır.
DuckDB-nin planı indekslərdən sonra da dəyişmədiyi üçün əlavə yan təcrübə (9.6 mln sətir,
84 row group) əlavə edilib.  
**Rədd edilən alternativ:** (a) İndeksləri əvvəlcədən `schema.sql`-ə qoymaq; (b) plan
dəyişmədiyini gizlədib yalnız median fərqini "sürətlənmə" kimi təqdim etmək; (c) "daha
sürətli" görünmək üçün sorğunu dəyişmək.  
**Səbəb:** İndeksləri DDL-ə qoysaydıq, "indeksdən əvvəl" ölçməsi mümkün olmazdı. DuckDB
sütunlu bazadır: 25 000 sətirlik `fact_event` bir row group-dur və sorğu bütün ili
aqreqasiya edir, ona görə planner `SEQ_SCAN`-ı üstün tutur; medianın 0.017168 → 0.015461 s
düşməsi soba istiləşməsi / səs-küydür (plan CPU time 12.03 → 9.99 ms, Total Time isə
0.0127 → 0.0133 s). Əsl indeks effekti çox row group-lu cədvəldə görünür (Index Scan,
0.018674 → 0.002418 s, ×7.72; indeks silinəndə yenidən Sequential Scan 0.019360 s).
Dürüst nəticə qiymətləndirmədə daha çox dəyər verir.  
**Nəticə:** `plan_changed: false`, `index_scan_used_before/after: false`; 6 indeks ~0.06 s-də
yaradılır; yan təcrübə indeksin nə vaxt işlədiyini göstərir.

---

## Qərar 6 — DuckDB (PostgreSQL əvəzinə) və SQLAlchemy `text()` ilə bağlı parametrlər

**Kontekst:** DDL həm PostgreSQL, həm DuckDB-də yazıla bilərdi; tapşırıq `range()` və
`QUALIFY` kimi DuckDB xüsusiyyətlərini xatırladır; mühitdə PostgreSQL serveri yoxdur.  
**Qərar:** **DuckDB 2.0.1** fayl bazası (`data/db/w3_2026201145.duckdb`) + SQLAlchemy
2.1.10 (`duckdb-engine`). Bütün sorğular `text()` və `:param` bağlı parametrlərlə icra
olunur; yükləmə `read_csv_auto(:path)` və `INSERT … SELECT` ilə set-based edilir.  
**Rədd edilən alternativ:** PostgreSQL serveri qurmaq və ya Python dövrləri ilə sətir-sətir
`executemany`.  
**Səbəb:** DuckDB quraşdırma tələb etmir, layihə tam reproduksiya olunur və tapşırığın
təklif etdiyi `range()` / `QUALIFY` alətlərini yerli dəstəkləyir. `executemany` benchmarkı
(2 000 sətir: 2.4904 s vs set-based 0.1058 s, ×23.54) göstərir ki, sətir-sətir yükləmə
25 000 sətirdə də qat-qat yavaş olardı. Bağlı parametrlər isə SQL injection-a qarşı əsas
müdafiədir (bölmə 6).  
**Nəticə:** Tam yenidənqurma `python run_all.py` ilə təxminən 31 saniyə çəkir; xarici
server və ya istifadəçi hüquqları lazım deyil.

---

## Qərar 7 — 5(d): all-time anti-join boş çıxır — əlavə `:since` kəsimi

**Kontekst:** 5(d) "heç vaxt istifadə olunmamış elementlər" soruşur. Xam datada 300 filmin
hamısı satılıb, ona görə all-time anti-join 0 sətir qaytarır.  
**Qərar:** Əsas sorğu (`q5d_unused_items.sql`) all-time anti-join kimi saxlanılır və 0 sətir
nəticəsi dürüst göstərilir; əlavə olaraq parametrli `q5d_unused_items_since.sql` yazılıb
(`:since = MAX(full_date) − 13 gün = 2026-11-15`, son 14 gündə satılmayan filmlər → 8 film).  
**Rədd edilən alternativ:** Süni olaraq bəzi filmləri fakt cədvəlindən silmək və ya
"aktiv olmayan" filmləri uydurmaq.  
**Səbəb:** Dataya müdaxilə etmədən anti-join-in həm boş, həm də boş olmayan nəticədə doğru
işlədiyini göstərmək lazım idi. `:since` pəncərəsi real biznes sualıdır ("son 2 həftədə
hansı filmlər satılmayıb?") və parametr bağlı ötürülür.  
**Nəticə:** All-time: 0 sətir (300/300 film istifadədə, hər filmə 57–108 satış). Son 14
gün: 8 film — `item_id` 74, 82, 132, 136, 148, 170, 291, 293.

---

## Qərar 8 — 5(a) və 5(e)-də iki fərqli "filial" anlayışının ayrılması

**Kontekst:** `fact_event.branch_key` satışın baş verdiyi filialdır; `dim_person.branch_key`
isə tamaşaçının üzvülük (yaşayış) filialıdır. Xam datada `events.branch == people.branch`
yalnız 33.31%-dir.  
**Qərar:** 5(a) və 5(c)-də filial = **satış filialı** (`fact_event.branch_key`); 5(e)-də
isə SCD2 vs SCD1 müqayisəsi **`dim_person` atributu** üzrə aparılır (tamaşaçının hadisə
tarixindəki filialı vs cari filialı). Hər iki şey `REPORT.md`-də ayrıca izah olunub.  
**Rədd edilən alternativ:** 5(a)-da `dim_person.branch_key`-i istifadə etmək və ya 5(e)-də
satış filialını götürmək.  
**Səbəb:** 5(a) filialın satış fəaliyyətini ölçür — bilet həmin filialda satılıb, deməli
gəlir satış filialına yazılmalıdır. 5(e)-nin sualı isə məhz SCD-in atribut dəyişikliyinə
təsiridir; orada satış filialı götürülsəydi, SCD2 və SCD1 eyni nəticə verərdi və sual mənasız
olardı. `events.branch == people.branch` uyğunsuzluğu xəta deyil: generator hər tamaşaçının
alışlarını 3 filial arasında təsadüfi paylaşdırır.  
**Nəticə:** 5(a): Nərimanov 8 428 / Nəsimi 8 225 / Xətai 8 347 hadisə; 5(e) SCD2: 8 129 /
8 652 / 8 219, SCD1: 7 988 / 8 650 / 8 362. Hər iki cədvəlin cəmi 25 000 hadisə və
1 278 916.83 AZN-dir.
