# Ringkasan eksperimen imgsign

Simpangan baku memakai sample standard deviation (ddof=1); p95 memakai quantile 0.95.
Overhead dihitung sebagai `(mean_K - mean_K0) / mean_K0 * 100%`; selisih K1 vs K2 adalah `mean_K2 - mean_K1`.

## Statistik metrik

| Metrik | Kondisi | n | Rata-rata | SD | Median | p95 | Overhead vs K0 (%) | K2 - K1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pipeline_ms | K0 | 20 | 102607.7500 | 7597.7894 | 102560.5000 | 113688.9500 |  | 263.8000 |
| pipeline_ms | K1 | 20 | 116180.5500 | 8317.3543 | 114481.5000 | 130653.1500 | 13.2279 | 263.8000 |
| pipeline_ms | K2 | 20 | 116444.3500 | 10733.4843 | 114763.5000 | 129802.4000 | 13.4849 | 263.8000 |
| sign_ms | K0 | 0 |  |  |  |  |  | -96.4167 |
| sign_ms | K1 | 60 | 10735.9500 | 692.8729 | 10549.0000 | 11356.3500 |  | -96.4167 |
| sign_ms | K2 | 60 | 10639.5333 | 338.9968 | 10544.0000 | 10973.2000 |  | -96.4167 |
| admission_ms | K0 | 0 |  |  |  |  |  | -115.4690 |
| admission_ms | K1 | 29 | 5920.2207 | 505.4221 | 6031.0000 | 6677.6000 |  | -115.4690 |
| admission_ms | K2 | 29 | 5804.7517 | 429.9616 | 5929.0000 | 6294.2000 |  | -115.4690 |
| apply_ms | K0 | 20 | 249.8500 | 192.8614 | 200.5000 | 442.5000 |  | -262.4000 |
| apply_ms | K1 | 20 | 6535.4000 | 382.4853 | 6446.5000 | 7297.4000 | 2515.7294 | -262.4000 |
| apply_ms | K2 | 20 | 6273.0000 | 203.6871 | 6247.0000 | 6501.0500 | 2410.7064 | -262.4000 |

## Uji Mann-Whitney U

Uji dua sisi dengan alpha 0.05. Baris dengan p-value kosong tidak memiliki sampel pada salah satu kelompok.

| Metrik | Perbandingan | U | p-value | Signifikan |
|---|---|---:|---:|---|
| pipeline_ms | K0_vs_K1 | 34.0000 | 0.0000 | yes |
| pipeline_ms | K0_vs_K2 | 35.0000 | 0.0000 | yes |
| pipeline_ms | K1_vs_K2 | 202.0000 | 0.9676 | no |
| sign_ms | K0_vs_K1 |  |  |  |
| sign_ms | K0_vs_K2 |  |  |  |
| sign_ms | K1_vs_K2 | 1837.0000 | 0.8480 | no |
| admission_ms | K0_vs_K1 |  |  |  |
| admission_ms | K0_vs_K2 |  |  |  |
| admission_ms | K1_vs_K2 | 507.0000 | 0.1811 | no |
| apply_ms | K0_vs_K1 | 0.0000 | 0.0000 | yes |
| apply_ms | K0_vs_K2 | 0.0000 | 0.0000 | yes |
| apply_ms | K1_vs_K2 | 285.5000 | 0.0215 | yes |

## Ukuran artefak

Rasio rata-rata total artifact bytes K2/K1: 4.6963.

## Boxplot

Dibuat untuk pipeline_ms, sign_ms, dan admission_ms sebagai file PNG di direktori hasil yang dipilih.

## Resource comparison

Bars show the mean across recorded windows; error bars show sample standard deviation. CPU is accumulated CPU time (verifier CPU is idle-adjusted and divided by request count); memory is peak MiB. Missing measurements are labeled `no data`, not treated as zero. Check `resources.csv` warning column before interpreting the charts (294 rows have warnings).

- [resource-performance.png](resource-performance.png)
- [resource-concurrent-pipelines.png](resource-concurrent-pipelines.png)
- [resource-concurrent-admission.png](resource-concurrent-admission.png)
