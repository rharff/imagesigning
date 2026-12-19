# Ringkasan eksperimen imgsign

Simpangan baku memakai sample standard deviation (ddof=1); p95 memakai quantile 0.95.
Overhead dihitung sebagai `(mean_K - mean_K0) / mean_K0 * 100%`; selisih K1 vs K2 adalah `mean_K2 - mean_K1`.

## Statistik metrik

| Metrik | Kondisi | n | Rata-rata | SD | Median | p95 | Overhead vs K0 (%) | K2 - K1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pipeline_ms (berurutan) | K0 | 20 | 102607.7500 | 7597.7894 | 102560.5000 | 113688.9500 |  | 263.8000 |
| pipeline_ms (berurutan) | K1 | 20 | 116180.5500 | 8317.3543 | 114481.5000 | 130653.1500 | 13.2279 | 263.8000 |
| pipeline_ms (berurutan) | K2 | 20 | 116444.3500 | 10733.4843 | 114763.5000 | 129802.4000 | 13.4849 | 263.8000 |
| durasi putaran pipeline (P=3) | K0 | 5 | 261590.0000 | 16490.2482 | 262766.0000 | 280995.2000 |  | -86332.6000 |
| durasi putaran pipeline (P=3) | K1 | 5 | 323696.2000 | 171705.2353 | 253749.0000 | 557193.2000 | 23.7418 | -86332.6000 |
| durasi putaran pipeline (P=3) | K2 | 5 | 237363.6000 | 14531.2670 | 235522.0000 | 255212.2000 | -9.2612 | -86332.6000 |
| durasi putaran pipeline (P=5) | K0 | 4 | 375581.2500 | 28733.5758 | 377046.0000 | 401067.1000 |  | -156703.2000 |
| durasi putaran pipeline (P=5) | K1 | 5 | 519253.2000 | 287228.8412 | 404656.0000 | 911382.8000 | 38.2532 | -156703.2000 |
| durasi putaran pipeline (P=5) | K2 | 5 | 362550.0000 | 22865.2615 | 360252.0000 | 384218.8000 | -3.4696 | -156703.2000 |
| sign_ms (berurutan) | K0 | 0 |  |  |  |  |  | 80.9000 |
| sign_ms (berurutan) | K1 | 20 | 10571.1500 | 146.9229 | 10535.0000 | 10597.3500 |  | 80.9000 |
| sign_ms (berurutan) | K2 | 20 | 10652.0500 | 498.2826 | 10534.0000 | 10687.5000 |  | 80.9000 |
| sign_ms (konkuren P=3) | K0 | 0 |  |  |  |  |  | -584.8000 |
| sign_ms (konkuren P=3) | K1 | 15 | 11131.2667 | 1317.3055 | 10582.0000 | 13288.3000 |  | -584.8000 |
| sign_ms (konkuren P=3) | K2 | 15 | 10546.4667 | 16.0351 | 10541.0000 | 10569.8000 |  | -584.8000 |
| sign_ms (konkuren P=5) | K0 | 0 |  |  |  |  |  | 54.7600 |
| sign_ms (konkuren P=5) | K1 | 25 | 10630.6000 | 137.7301 | 10582.0000 | 10932.0000 |  | 54.7600 |
| sign_ms (konkuren P=5) | K2 | 25 | 10685.3600 | 279.4063 | 10594.0000 | 11141.2000 |  | 54.7600 |
| admission_ms (berurutan) | K0 | 0 |  |  |  |  |  | -143.4000 |
| admission_ms (berurutan) | K1 | 20 | 6196.8500 | 276.5325 | 6147.5000 | 6694.3500 |  | -143.4000 |
| admission_ms (berurutan) | K2 | 20 | 6053.4500 | 180.8467 | 6033.0000 | 6320.2000 |  | -143.4000 |
| admission_ms (konkuren C=1) | K0 | 0 |  |  |  |  |  | -111.1333 |
| admission_ms (konkuren C=1) | K1 | 3 | 5717.8667 | 26.0387 | 5729.8000 | 5735.2000 |  | -111.1333 |
| admission_ms (konkuren C=1) | K2 | 3 | 5606.7333 | 30.4851 | 5590.5000 | 5636.7600 |  | -111.1333 |
| admission_ms (konkuren C=5) | K0 | 0 |  |  |  |  |  | -20.8667 |
| admission_ms (konkuren C=5) | K1 | 3 | 5101.3000 | 24.6876 | 5103.7000 | 5122.6000 |  | -20.8667 |
| admission_ms (konkuren C=5) | K2 | 3 | 5080.4333 | 6.4010 | 5080.3000 | 5086.2400 |  | -20.8667 |
| admission_ms (konkuren C=10) | K0 | 0 |  |  |  |  |  | -28.2000 |
| admission_ms (konkuren C=10) | K1 | 3 | 5097.3000 | 12.7754 | 5102.2000 | 5106.4300 |  | -28.2000 |
| admission_ms (konkuren C=10) | K2 | 3 | 5069.1000 | 20.2067 | 5068.5000 | 5087.4900 |  | -28.2000 |
| apply_ms | K0 | 20 | 249.8500 | 192.8614 | 200.5000 | 442.5000 |  | -262.4000 |
| apply_ms | K1 | 20 | 6535.4000 | 382.4853 | 6446.5000 | 7297.4000 | 2515.7294 | -262.4000 |
| apply_ms | K2 | 20 | 6273.0000 | 203.6871 | 6247.0000 | 6501.0500 | 2410.7064 | -262.4000 |

## Uji Mann-Whitney U

Uji dua sisi dengan alpha 0.05. Baris dengan p-value kosong tidak memiliki sampel pada salah satu kelompok.

| Metrik | Perbandingan | U | p-value | Signifikan |
|---|---|---:|---:|---|
| pipeline_ms (berurutan) | K0_vs_K1 | 34.0000 | 0.0000 | yes |
| pipeline_ms (berurutan) | K0_vs_K2 | 35.0000 | 0.0000 | yes |
| pipeline_ms (berurutan) | K1_vs_K2 | 202.0000 | 0.9676 | no |
| durasi putaran pipeline (P=3) | K0_vs_K1 | 14.0000 | 0.8413 | no |
| durasi putaran pipeline (P=3) | K0_vs_K2 | 22.0000 | 0.0556 | no |
| durasi putaran pipeline (P=3) | K1_vs_K2 | 19.0000 | 0.2222 | no |
| durasi putaran pipeline (P=5) | K0_vs_K1 | 4.0000 | 0.1905 | no |
| durasi putaran pipeline (P=5) | K0_vs_K2 | 12.0000 | 0.7302 | no |
| durasi putaran pipeline (P=5) | K1_vs_K2 | 19.0000 | 0.2222 | no |
| sign_ms (berurutan) | K0_vs_K1 |  |  |  |
| sign_ms (berurutan) | K0_vs_K2 |  |  |  |
| sign_ms (berurutan) | K1_vs_K2 | 187.5000 | 0.7451 | no |
| sign_ms (konkuren P=3) | K0_vs_K1 |  |  |  |
| sign_ms (konkuren P=3) | K0_vs_K2 |  |  |  |
| sign_ms (konkuren P=3) | K1_vs_K2 | 131.5000 | 0.4425 | no |
| sign_ms (konkuren P=5) | K0_vs_K1 |  |  |  |
| sign_ms (konkuren P=5) | K0_vs_K2 |  |  |  |
| sign_ms (konkuren P=5) | K1_vs_K2 | 289.0000 | 0.6554 | no |
| admission_ms (berurutan) | K0_vs_K1 |  |  |  |
| admission_ms (berurutan) | K0_vs_K2 |  |  |  |
| admission_ms (berurutan) | K1_vs_K2 | 270.0000 | 0.0601 | no |
| admission_ms (konkuren C=1) | K0_vs_K1 |  |  |  |
| admission_ms (konkuren C=1) | K0_vs_K2 |  |  |  |
| admission_ms (konkuren C=1) | K1_vs_K2 | 9.0000 | 0.1000 | no |
| admission_ms (konkuren C=5) | K0_vs_K1 |  |  |  |
| admission_ms (konkuren C=5) | K0_vs_K2 |  |  |  |
| admission_ms (konkuren C=5) | K1_vs_K2 | 7.0000 | 0.4000 | no |
| admission_ms (konkuren C=10) | K0_vs_K1 |  |  |  |
| admission_ms (konkuren C=10) | K0_vs_K2 |  |  |  |
| admission_ms (konkuren C=10) | K1_vs_K2 | 8.0000 | 0.2000 | no |
| apply_ms | K0_vs_K1 | 0.0000 | 0.0000 | yes |
| apply_ms | K0_vs_K2 | 0.0000 | 0.0000 | yes |
| apply_ms | K1_vs_K2 | 285.5000 | 0.0215 | yes |

## Ukuran artefak

Rasio rata-rata total artifact bytes K2/K1: 4.6963.

## Boxplot

Semua grafik menyertakan legenda untuk K0/K1/K2, P, C, dan n. Grafik pipeline_ms memisahkan build berurutan dan putaran konkuren P=3/P=5. Durasi putaran konkuren adalah waktu keseluruhan dari mulai sampai seluruh build pada putaran selesai, bukan latensi satu build; putaran dengan build gagal tidak dihitung. Nilai n pada panel konkuren adalah jumlah putaran valid. Grafik pipeline ditampilkan dalam detik, sementara statistik ringkasan menggunakan milidetik. Grafik sign_ms memisahkan pengujian berurutan, konkuren P=3, dan konkuren P=5; admission_ms memisahkan pengujian berurutan dan konkuren C=1, C=5, serta C=10. Setiap panel memakai rentang sumbu-Y tersendiri, jadi perhatikan angka skala saat membandingkan panel. Sampel admission konkuren adalah rata-rata per putaran (n=3 per kondisi dan level C), sedangkan sampel berurutan berasal dari run individual. Pada P=3/P=5, build dalam putaran yang sama berjalan bersamaan sehingga uji Mann–Whitney berbasis build bersifat eksploratif karena sampel dapat berkorelasi.

## Resource (CPU dan memori)

Nilai ditulis sebagai mean ± simpangan baku sampel. CPU adalah waktu CPU akumulatif dalam detik; memori adalah puncak MiB selama window. `n` menunjukkan jumlah window dengan data untuk metrik tersebut.

### Performa Jenkins berurutan

Setiap kondisi memiliki 20 window. `pod_total` mencakup seluruh container di Pod agent; `node` adalah penggunaan seluruh node K3s selama window.

| Kondisi | Buildah CPU / peak MiB | imgsign CPU / peak MiB | Total Pod agent CPU / peak MiB | Node CPU / peak MiB |
|---|---|---|---|---|
| K0 | 45.27 ± 0.94 (n=20) / 115.20 ± 66.86 (n=20) | — (n=0) / — (n=0) | 55.53 ± 1.41 (n=20) / 384.76 ± 76.50 (n=20) | 74.39 ± 14.59 (n=20) / 7694.49 ± 934.60 (n=20) |
| K1 | 45.35 ± 0.73 (n=20) / 120.97 ± 61.59 (n=20) | 0.03 ± 0.02 (n=20) / 3.45 ± 2.89 (n=20) | 56.01 ± 1.13 (n=20) / 387.22 ± 62.27 (n=20) | 107.42 ± 33.12 (n=20) / 7612.50 ± 936.19 (n=20) |
| K2 | 45.62 ± 1.11 (n=20) / 131.63 ± 78.90 (n=20) | 0.03 ± 0.02 (n=20) / 1.96 ± 1.79 (n=20) | 56.32 ± 1.75 (n=20) / 401.65 ± 82.80 (n=20) | 92.96 ± 52.08 (n=20) / 7648.57 ± 961.66 (n=20) |

### Pipeline Jenkins konkuren

`P` adalah jumlah pipeline yang dijalankan bersamaan; tiap kondisi dan P terdiri dari lima putaran. Nilai container dan total Pod agent merupakan agregat seluruh Pod agent dalam satu putaran, bukan rata-rata per Pod.

| P | Kondisi | Buildah CPU / peak MiB | imgsign CPU / peak MiB | Total Pod agent CPU / peak MiB | Node CPU / peak MiB |
|---:|---|---|---|---|---|
| 3 | K0 | 158.07 ± 1.82 (n=5) / 397.23 ± 140.83 (n=5) | — (n=0) / — (n=0) | 190.04 ± 6.58 (n=5) / 1229.34 ± 193.50 (n=5) | 341.76 ± 62.09 (n=5) / 8025.40 ± 161.13 (n=5) |
| 3 | K1 | 180.74 ± 25.84 (n=5) / 498.92 ± 293.03 (n=5) | 0.11 ± 0.06 (n=5) / 6.52 ± 5.54 (n=5) | 218.34 ± 26.82 (n=5) / 1380.02 ± 292.75 (n=5) | 398.00 ± 80.80 (n=5) / 7927.49 ± 79.88 (n=5) |
| 3 | K2 | 201.39 ± 4.87 (n=5) / 500.75 ± 240.48 (n=5) | 0.11 ± 0.03 (n=5) / 4.84 ± 2.03 (n=5) | 246.31 ± 5.68 (n=5) / 1369.35 ± 243.88 (n=5) | 402.59 ± 17.88 (n=5) / 8285.33 ± 283.36 (n=5) |
| 5 | K0 | 359.16 ± 12.53 (n=5) / 765.23 ± 216.17 (n=5) | — (n=0) / — (n=0) | 431.75 ± 9.69 (n=5) / 2072.72 ± 256.03 (n=5) | 828.81 ± 114.43 (n=5) / 8867.14 ± 259.38 (n=5) |
| 5 | K1 | 356.58 ± 18.28 (n=5) / 736.62 ± 159.88 (n=5) | 0.20 ± 0.03 (n=5) / 9.93 ± 5.23 (n=5) | 438.09 ± 25.91 (n=5) / 2064.30 ± 167.99 (n=5) | 878.24 ± 214.65 (n=5) / 8984.40 ± 170.62 (n=5) |
| 5 | K2 | 350.47 ± 19.00 (n=5) / 565.98 ± 113.80 (n=5) | 0.20 ± 0.06 (n=5) / 7.66 ± 5.45 (n=5) | 427.34 ± 23.20 (n=5) / 1857.09 ± 116.00 (n=5) | 724.30 ± 85.67 (n=5) / 8746.27 ± 347.86 (n=5) |

### Concurrent admission

`C` adalah jumlah request admission bersamaan. Verifier CPU sudah dikurangi baseline idle dan dibagi jumlah request yang tercatat; memori adalah puncak selama window putaran. Nilai node mencakup seluruh node, bukan hanya verifier.

| Kondisi | C | Verifier CPU per request (s) | Verifier peak MiB | Node CPU (s) | Node peak MiB |
|---|---:|---:|---:|---:|---:|
| K1 | 1 | 0.00538 ± 0.00026 (n=3) | 10.26 ± 0.15 (n=3) | 117.85 ± 21.55 (n=3) | 7215.05 ± 70.38 (n=3) |
| K1 | 5 | 0.00447 ± 0.00068 (n=3) | 10.22 ± 0.26 (n=3) | 17.57 ± 1.55 (n=3) | 7340.88 ± 16.29 (n=3) |
| K1 | 10 | 0.00443 ± 0.00060 (n=3) | 11.89 ± 1.05 (n=3) | — (n=0) | 7434.47 ± 128.34 (n=3) |
| K2 | 1 | 0.00531 ± 0.00015 (n=3) | 9.56 ± 0.16 (n=3) | 104.96 ± 16.27 (n=3) | 7245.24 ± 63.17 (n=3) |
| K2 | 5 | 0.00488 ± 0.00102 (n=3) | 10.02 ± 0.26 (n=3) | 16.63 ± 2.82 (n=3) | 7265.21 ± 56.72 (n=3) |
| K2 | 10 | 0.00380 ± 0.00164 (n=3) | 10.71 ± 0.85 (n=3) | — (n=0) | 7406.17 ± 142.18 (n=3) |

### Catatan interpretasi

- 294 dari 396 baris memiliki setidaknya satu warning. Konfigurasi collector memakai `SCRAPE_INTERVAL_S=30` s; ambang tiga interval adalah 90 s. Ada 24 baris resource dengan window di bawah ambang dan 6 baris tanpa sampel CPU node.
- Counter CPU yang belum ada di awal window membuat collector memakai baseline nol; nilai CPU terkait dapat terhitung lebih rendah. Karena itu warning bukan alasan untuk membuang seluruh baris—periksa per metrik dan komponennya. Baris `imgsign` K0 tanpa data memang diharapkan karena K0 tidak menjalankan container signer.
- Agregat concurrent pipeline adalah total konsumsi per putaran. Untuk mendapatkan puncak memori rata-rata per Pod secara tepat, perlu query Prometheus yang mempertahankan label Pod; membagi puncak agregat dengan P hanya menghasilkan pendekatan.
- CPU dalam detik adalah konsumsi akumulatif selama window, bukan persentase penggunaan CPU. Durasi window dapat berbeda, jadi bandingkan nilai node dan total antar-kondisi dengan memperhatikan durasi serta jumlah pipeline/request yang diselesaikan.
- Tabel menampilkan window mentah. K0/P=5 mencakup putaran 5 yang memiliki build gagal; anomali dan estimasi terpisah dicatat di `anomalies.csv`.

### Grafik resource

- [Performa berurutan](resource-performance.png)
- [Pipeline konkuren](resource-concurrent-pipelines.png)
- [Admission konkuren](resource-concurrent-admission.png)
