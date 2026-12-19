# 5(e) Filiallar üzrə gəlir: SCD2 (tarixi versiya) vs SCD1 (cari filial)

- SQL: `queries/q5e_scd2_vs_scd1_branch_revenue.sql`
- Parametrlər (bind): `{}`
- Sətir sayı: 3 · median icra vaxtı: 0.013817 s (3 ölçmə: [0.013817, 0.014228, 0.013418])

| branch_name | events_scd2 | revenue_scd2 | events_scd1 | revenue_scd1 | events_diff | revenue_diff_scd2_minus_scd1 | diff_pct_of_scd1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Nərimanov | 8129 | 414710.38 | 7988 | 406640.28 | 141 | 8070.10 | 1.98 |
| Nəsimi | 8652 | 443306.80 | 8650 | 444085.13 | 2 | -778.33 | -0.18 |
| Xətai | 8219 | 420899.65 | 8362 | 428191.42 | -143 | -7291.77 | -1.7 |
