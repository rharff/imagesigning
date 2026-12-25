# Ringkasan eksperimen imgsign

Simpangan baku memakai sample standard deviation (ddof=1); p95 memakai quantile 0.95.
Overhead dihitung sebagai `(mean_K - mean_K0) / mean_K0 * 100%`; selisih K1 vs K2 adalah `mean_K2 - mean_K1`.

## Statistik metrik

| Metrik | Kondisi | n | Rata-rata | SD | Median | p95 | Overhead vs K0 (%) | K2 - K1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pipeline_ms (berurutan) | K0 | 20 | 109092.8000 | 25952.7364 | 105428.5000 | 134438.6500 |  | 55.5500 |
| pipeline_ms (berurutan) | K1 | 20 | 115096.5500 | 17519.8230 | 111329.0000 | 145068.0500 | 5.5033 | 55.5500 |
| pipeline_ms (berurutan) | K2 | 20 | 115152.1000 | 17262.2765 | 114791.0000 | 144017.5000 | 5.5543 | 55.5500 |
| durasi putaran pipeline (P=3) | K0 | 20 | 220915.2500 | 34711.7737 | 207014.0000 | 285411.5000 |  | 4941.8553 |
| durasi putaran pipeline (P=3) | K1 | 20 | 230965.2500 | 29812.8672 | 218358.0000 | 274535.3500 | 4.5493 | 4941.8553 |
| durasi putaran pipeline (P=3) | K2 | 19 | 235907.1053 | 39488.6007 | 213003.0000 | 301226.3000 | 6.7862 | 4941.8553 |
| durasi putaran pipeline (P=5) | K0 | 20 | 349587.6000 | 56952.8354 | 334922.0000 | 440016.9000 |  | 1909.8000 |
| durasi putaran pipeline (P=5) | K1 | 20 | 353401.7000 | 54141.3836 | 334317.5000 | 446711.8500 | 1.0910 | 1909.8000 |
| durasi putaran pipeline (P=5) | K2 | 20 | 355311.5000 | 48810.5308 | 338628.0000 | 450590.6000 | 1.6373 | 1909.8000 |
| sign_ms (berurutan) | K0 | 0 |  |  |  |  |  | -193.2000 |
| sign_ms (berurutan) | K1 | 20 | 9251.4500 | 862.8905 | 8719.5000 | 10532.7000 |  | -193.2000 |
| sign_ms (berurutan) | K2 | 20 | 9058.2500 | 777.4706 | 8714.0000 | 10962.6000 |  | -193.2000 |
| sign_ms (konkuren P=3) | K0 | 0 |  |  |  |  |  | -94.8667 |
| sign_ms (konkuren P=3) | K1 | 60 | 9578.7500 | 1341.9262 | 8712.5000 | 12741.2000 |  | -94.8667 |
| sign_ms (konkuren P=3) | K2 | 60 | 9483.8833 | 1726.3892 | 8721.0000 | 12736.0000 |  | -94.8667 |
| sign_ms (konkuren P=5) | K0 | 0 |  |  |  |  |  | 129.8200 |
| sign_ms (konkuren P=5) | K1 | 100 | 9840.3000 | 1920.7984 | 8954.5000 | 12743.8500 |  | 129.8200 |
| sign_ms (konkuren P=5) | K2 | 100 | 9970.1200 | 1598.1500 | 10513.5000 | 12748.0500 |  | 129.8200 |
| admission_ms (berurutan) | K0 | 0 |  |  |  |  |  | -177.5500 |
| admission_ms (berurutan) | K1 | 20 | 5941.9000 | 318.9270 | 5844.0000 | 6480.2500 |  | -177.5500 |
| admission_ms (berurutan) | K2 | 20 | 5764.3500 | 411.9252 | 5714.0000 | 6401.7500 |  | -177.5500 |
| admission_ms (konkuren C=1) | K0 | 0 |  |  |  |  |  | -168.3400 |
| admission_ms (konkuren C=1) | K1 | 20 | 5866.7050 | 439.7723 | 5807.5000 | 6726.4950 |  | -168.3400 |
| admission_ms (konkuren C=1) | K2 | 20 | 5698.3650 | 280.3762 | 5603.4000 | 6115.6850 |  | -168.3400 |
| admission_ms (konkuren C=5) | K0 | 0 |  |  |  |  |  | -391.6650 |
| admission_ms (konkuren C=5) | K1 | 20 | 5554.2100 | 1001.1962 | 5234.1500 | 6752.5500 |  | -391.6650 |
| admission_ms (konkuren C=5) | K2 | 20 | 5162.5450 | 336.8334 | 5056.1500 | 5838.1600 |  | -391.6650 |
| admission_ms (konkuren C=10) | K0 | 0 |  |  |  |  |  | -202.3000 |
| admission_ms (konkuren C=10) | K1 | 20 | 5336.2550 | 414.0895 | 5222.2500 | 6126.9250 |  | -202.3000 |
| admission_ms (konkuren C=10) | K2 | 20 | 5133.9550 | 294.6963 | 5014.5000 | 5591.9750 |  | -202.3000 |
| apply_ms | K0 | 20 | 363.1000 | 325.9370 | 197.0000 | 969.8000 |  | -205.3500 |
| apply_ms | K1 | 20 | 6247.6000 | 432.8059 | 6130.0000 | 6783.9500 | 1620.6279 | -205.3500 |
| apply_ms | K2 | 20 | 6042.2500 | 527.5865 | 5939.5000 | 6759.7000 | 1564.0733 | -205.3500 |

## Uji Mann-Whitney U

Uji dua sisi dengan alpha 0.05. Baris dengan p-value kosong tidak memiliki sampel pada salah satu kelompok.

| Metrik | Perbandingan | U | p-value | Signifikan |
|---|---|---:|---:|---|
| pipeline_ms (berurutan) | K0_vs_K1 | 145.0000 | 0.1404 | no |
| pipeline_ms (berurutan) | K0_vs_K2 | 141.0000 | 0.1136 | no |
| pipeline_ms (berurutan) | K1_vs_K2 | 200.0000 | 1.0000 | no |
| durasi putaran pipeline (P=3) | K0_vs_K1 | 142.0000 | 0.1199 | no |
| durasi putaran pipeline (P=3) | K0_vs_K2 | 129.0000 | 0.0891 | no |
| durasi putaran pipeline (P=3) | K1_vs_K2 | 188.0000 | 0.9664 | no |
| durasi putaran pipeline (P=5) | K0_vs_K1 | 185.0000 | 0.6949 | no |
| durasi putaran pipeline (P=5) | K0_vs_K2 | 178.0000 | 0.5609 | no |
| durasi putaran pipeline (P=5) | K1_vs_K2 | 184.0000 | 0.6750 | no |
| sign_ms (berurutan) | K0_vs_K1 |  |  |  |
| sign_ms (berurutan) | K0_vs_K2 |  |  |  |
| sign_ms (berurutan) | K1_vs_K2 | 226.5000 | 0.4817 | no |
| sign_ms (konkuren P=3) | K0_vs_K1 |  |  |  |
| sign_ms (konkuren P=3) | K0_vs_K2 |  |  |  |
| sign_ms (konkuren P=3) | K1_vs_K2 | 1670.0000 | 0.4966 | no |
| sign_ms (konkuren P=5) | K0_vs_K1 |  |  |  |
| sign_ms (konkuren P=5) | K0_vs_K2 |  |  |  |
| sign_ms (konkuren P=5) | K1_vs_K2 | 4648.0000 | 0.3904 | no |
| admission_ms (berurutan) | K0_vs_K1 |  |  |  |
| admission_ms (berurutan) | K0_vs_K2 |  |  |  |
| admission_ms (berurutan) | K1_vs_K2 | 266.0000 | 0.0764 | no |
| admission_ms (konkuren C=1) | K0_vs_K1 |  |  |  |
| admission_ms (konkuren C=1) | K0_vs_K2 |  |  |  |
| admission_ms (konkuren C=1) | K1_vs_K2 | 239.0000 | 0.2977 | no |
| admission_ms (konkuren C=5) | K0_vs_K1 |  |  |  |
| admission_ms (konkuren C=5) | K0_vs_K2 |  |  |  |
| admission_ms (konkuren C=5) | K1_vs_K2 | 276.0000 | 0.0411 | yes |
| admission_ms (konkuren C=10) | K0_vs_K1 |  |  |  |
| admission_ms (konkuren C=10) | K0_vs_K2 |  |  |  |
| admission_ms (konkuren C=10) | K1_vs_K2 | 266.5000 | 0.0742 | no |
| apply_ms | K0_vs_K1 | 0.0000 | 0.0000 | yes |
| apply_ms | K0_vs_K2 | 0.0000 | 0.0000 | yes |
| apply_ms | K1_vs_K2 | 262.5000 | 0.0935 | no |

## Ukuran artefak

Rasio rata-rata total artifact bytes K2/K1: 4.6963.

## Boxplot

Semua grafik menyertakan legenda untuk K0/K1/K2, P, C, dan n. Grafik pipeline_ms memisahkan build berurutan dan putaran konkuren P=3/P=5. Durasi putaran konkuren adalah waktu keseluruhan dari mulai sampai seluruh build pada putaran selesai, bukan latensi satu build; putaran dengan build gagal tidak dihitung. Nilai n pada panel konkuren adalah jumlah putaran valid. Grafik pipeline ditampilkan dalam detik, sementara statistik ringkasan menggunakan milidetik. Grafik sign_ms memisahkan pengujian berurutan, konkuren P=3, dan konkuren P=5; admission_ms memisahkan pengujian berurutan dan konkuren C=1, C=5, serta C=10. Setiap panel memakai rentang sumbu-Y tersendiri, jadi perhatikan angka skala saat membandingkan panel. Sampel admission konkuren adalah rata-rata per putaran, bukan setiap request individual, sedangkan sampel berurutan berasal dari run individual. Pada P=3/P=5, build dalam putaran yang sama berjalan bersamaan sehingga uji Mann–Whitney berbasis build bersifat eksploratif karena sampel dapat berkorelasi.

## Resource (CPU dan memori)

Nilai ditulis sebagai mean ± simpangan baku sampel. CPU adalah waktu CPU akumulatif dalam detik; memori adalah puncak MiB selama window. `n` menunjukkan jumlah window dengan data untuk metrik tersebut.

### Performa Jenkins berurutan

`pod_total` mencakup seluruh container di Pod agent; `node` adalah penggunaan seluruh node K3s selama window.

| Kondisi | Buildah CPU / peak MiB | imgsign CPU / peak MiB | Total Pod agent CPU / peak MiB | Node CPU / peak MiB |
|---|---|---|---|---|
| K0 | 43.23 ± 0.57 (n=20) / 117.29 ± 58.93 (n=20) | — (n=0) / — (n=0) | 53.35 ± 0.61 (n=20) / 398.04 ± 62.74 (n=20) | 68.82 ± 22.64 (n=20) / 6194.55 ± 141.58 (n=20) |
| K1 | 43.64 ± 0.42 (n=20) / 139.71 ± 74.21 (n=20) | 0.02 ± 0.02 (n=20) / 2.02 ± 1.66 (n=20) | 53.81 ± 0.87 (n=20) / 419.30 ± 83.85 (n=20) | 81.96 ± 15.81 (n=20) / 6177.07 ± 77.99 (n=20) |
| K2 | 43.76 ± 0.48 (n=20) / 121.15 ± 68.33 (n=20) | 0.03 ± 0.02 (n=20) / 2.78 ± 1.52 (n=20) | 53.85 ± 2.49 (n=20) / 405.69 ± 67.14 (n=20) | 76.48 ± 18.07 (n=20) / 6184.96 ± 105.22 (n=20) |

### Pipeline Jenkins konkuren

`P` adalah jumlah pipeline yang dijalankan bersamaan. Nilai container dan total Pod agent merupakan agregat seluruh Pod agent dalam satu putaran, bukan rata-rata per Pod.

| P | Kondisi | Buildah CPU / peak MiB | imgsign CPU / peak MiB | Total Pod agent CPU / peak MiB | Node CPU / peak MiB |
|---:|---|---|---|---|---|
| 3 | K0 | 149.12 ± 4.93 (n=20) / 406.24 ± 165.61 (n=20) | — (n=0) / — (n=0) | 182.41 ± 5.41 (n=20) / 1262.24 ± 169.21 (n=20) | 251.15 ± 64.07 (n=20) / 6951.72 ± 161.07 (n=20) |
| 3 | K1 | 150.50 ± 6.52 (n=20) / 437.61 ± 187.46 (n=20) | 0.09 ± 0.02 (n=20) / 7.02 ± 2.38 (n=20) | 183.51 ± 8.85 (n=20) / 1298.16 ± 172.68 (n=20) | 324.74 ± 46.75 (n=20) / 7033.05 ± 200.33 (n=20) |
| 3 | K2 | 148.15 ± 9.09 (n=20) / 387.19 ± 153.45 (n=20) | 0.10 ± 0.03 (n=20) / 6.65 ± 2.10 (n=20) | 182.97 ± 9.18 (n=20) / 1276.16 ± 146.42 (n=20) | 298.73 ± 49.77 (n=20) / 7112.03 ± 382.51 (n=20) |
| 5 | K0 | 270.81 ± 8.15 (n=20) / 749.42 ± 208.59 (n=20) | — (n=0) / — (n=0) | 333.36 ± 8.24 (n=20) / 2212.64 ± 217.50 (n=20) | 501.33 ± 76.18 (n=20) / 7830.96 ± 226.51 (n=20) |
| 5 | K1 | 272.17 ± 10.27 (n=20) / 807.13 ± 232.23 (n=20) | 0.17 ± 0.05 (n=20) / 9.59 ± 5.78 (n=20) | 337.00 ± 11.50 (n=20) / 2259.38 ± 267.43 (n=20) | 597.51 ± 100.87 (n=20) / 7845.03 ± 253.67 (n=20) |
| 5 | K2 | 269.94 ± 10.70 (n=20) / 729.96 ± 273.09 (n=20) | 0.17 ± 0.04 (n=20) / 8.89 ± 4.48 (n=20) | 334.83 ± 12.05 (n=20) / 2215.95 ± 289.44 (n=20) | 581.39 ± 66.68 (n=20) / 7786.44 ± 253.13 (n=20) |

### Concurrent admission

`C` adalah jumlah request admission bersamaan. Verifier CPU sudah dikurangi baseline idle dan dibagi jumlah request yang tercatat; memori adalah puncak selama window putaran. Nilai node mencakup seluruh node, bukan hanya verifier.

| Kondisi | C | Verifier CPU per request (s) | Verifier peak MiB | Node CPU (s) | Node peak MiB |
|---|---:|---:|---:|---:|---:|
| K1 | 1 | 0.00564 ± 0.00064 (n=20) | 12.60 ± 2.03 (n=20) | 75.33 ± 7.48 (n=20) | 6127.12 ± 162.53 (n=20) |
| K1 | 5 | 0.00433 ± 0.00039 (n=20) | 12.58 ± 1.78 (n=20) | 15.68 ± 6.00 (n=20) | 6172.29 ± 86.06 (n=20) |
| K1 | 10 | 0.00488 ± 0.00112 (n=20) | 12.68 ± 1.71 (n=18) | 16.55 ± 3.59 (n=6) | 6225.92 ± 165.63 (n=20) |
| K2 | 1 | 0.00568 ± 0.00036 (n=20) | 10.61 ± 0.55 (n=20) | 76.14 ± 7.75 (n=20) | 6098.69 ± 161.02 (n=20) |
| K2 | 5 | 0.00482 ± 0.00070 (n=20) | 10.73 ± 0.33 (n=20) | 14.27 ± 5.12 (n=20) | 6168.73 ± 89.20 (n=20) |
| K2 | 10 | 0.00506 ± 0.00083 (n=20) | 10.35 ± 1.12 (n=19) | 15.42 ± 2.31 (n=6) | 6244.57 ± 171.74 (n=20) |

### Catatan interpretasi

- 703 dari 960 baris memiliki setidaknya satu warning. Konfigurasi collector memakai `SCRAPE_INTERVAL_S=30` s; ambang tiga interval adalah 90 s. Ada 172 baris resource dengan window di bawah ambang dan 28 baris tanpa sampel CPU node.
- Counter CPU yang belum ada di awal window membuat collector memakai baseline nol; nilai CPU terkait dapat terhitung lebih rendah. Karena itu warning bukan alasan untuk membuang seluruh baris—periksa per metrik dan komponennya. Baris `imgsign` K0 tanpa data memang diharapkan karena K0 tidak menjalankan container signer.
- Agregat concurrent pipeline adalah total konsumsi per putaran. Untuk mendapatkan puncak memori rata-rata per Pod secara tepat, perlu query Prometheus yang mempertahankan label Pod; membagi puncak agregat dengan P hanya menghasilkan pendekatan.
- CPU dalam detik adalah konsumsi akumulatif selama window, bukan persentase penggunaan CPU. Durasi window dapat berbeda, jadi bandingkan nilai node dan total antar-kondisi dengan memperhatikan durasi serta jumlah pipeline/request yang diselesaikan.
- Tabel resource menampilkan window mentah, termasuk putaran pipeline dengan build gagal jika datanya terkumpul (K2/P=3/putaran 14); statistik durasi pipeline mengecualikan putaran tersebut.

### Grafik resource

- [Performa berurutan](plots/boxplot/resource-performance/resource-performance.png)
- [Pipeline konkuren](plots/boxplot/resource-concurrent-pipelines/resource-concurrent-pipelines.png)
- [Admission konkuren](plots/boxplot/resource-concurrent-admission/resource-concurrent-admission.png)
