# Laporan Final Eksperimen

Tanggal: 2026-11-30

Hasil final tersimpan di [results/final/](./final/). File ini dipertahankan sebagai dokumentasi setelah dataset lama dibersihkan.

## Lingkungan

- K0 adalah baseline tanpa enforcement; K1 memakai verifier ECDSA; K2 memakai ML-DSA-65.
- Verifier K1/K2 Ready di namespace `security`; webhook memakai `failurePolicy: Fail` dan timeout 30 detik.
- Jenkins, K3s, dan Prometheus terhubung. Pengujian keamanan, performa, pipeline konkuren, admission konkuren, pengumpulan resource, dan analisis sudah dijalankan.

## Keamanan

120 server-side dry-run selesai (10 ulangan untuk setiap kombinasi kondisi dan skenario); tidak ada Pod eksperimen yang dibuat.

| Kondisi | S1 image sah | S2–S4 image tidak sah | False negative* | False positive* | Rata-rata `kubectl_ms` |
|---|---:|---:|---:|---:|---:|
| K0 | 10/10 allowed | 30/30 allowed | 30 | 0 | 132.9 ms |
| K1 | 10/10 allowed | 30/30 denied | 0 | 0 | 5265.3 ms |
| K2 | 10/10 allowed | 30/30 denied | 0 | 0 | 5186.7 ms |

K1/K2 menolak S2 (`no_signature`), S3 (`bad_signature`), dan S4 (`digest_mismatch`). Definisi false negative/positive mengikuti skrip eksperimen. Data ada di [security.csv](./final/security.csv); digest image ada di [security-images.env](./final/security-images.env).

## Performa dan analisis

`performance.csv` berisi 60 pengukuran build (20 per kondisi); `size.csv` berisi 40 baris ukuran. `pipeline_ms` di tabel berikut adalah pengukuran pipeline biasa, bukan window pipeline konkuren.

| Metrik | K0 | K1 | K2 |
|---|---:|---:|---:|
| Rata-rata `pipeline_ms` | 102607.8 | 116180.6 | 116444.4 |
| Rata-rata `apply_ms` | 249.9 | 6535.4 | 6273.0 |
| Rata-rata `sign_ms` | — | 10736.0 | 10639.5 |
| Rata-rata `admission_ms` | — | 5920.2 | 5804.8 |

Analisis Mann–Whitney: pipeline K0 vs K1/K2 berbeda signifikan (p < 0.001), K1 vs K2 tidak (p = 0.968); sign K1 vs K2 tidak berbeda signifikan (p = 0.848); admission K1 vs K2 tidak berbeda signifikan (p = 0.181). `admission_ms` pada ringkasan menggabungkan 20 pengukuran performa dan 9 rata-rata putaran concurrent admission per kondisi. Rasio rata-rata ukuran artefak K2/K1 adalah 4.6963.

Output analisis dan grafik: [summary.md](./final/summary.md), [summary.csv](./final/summary.csv), serta PNG di direktori final.

## Pipeline konkuren

30 window selesai: 5 putaran untuk setiap kombinasi K0/K1/K2 dan P=3/P=5. Seluruh 120 build unik telah terverifikasi; 119 sukses dan 1 gagal.

| Kondisi | P | Putaran bersih | Rata-rata durasi window bersih |
|---|---:|---:|---:|
| K0 | 3 | 5/5 | 261590 ms |
| K0 | 5 | 4/5 | 375581 ms |
| K1 | 3 | 5/5 | 323696 ms |
| K1 | 5 | 5/5 | 519253 ms |
| K2 | 3 | 5/5 | 237364 ms |
| K2 | 5 | 5/5 | 362550 ms |

K0/P=5 putaran 5 mencatat build #69 gagal pada stage Push Image; Jenkins melaporkan koneksi ke layanan autentikasi GHCR `authzd` tidak tersedia. Pengguna melaporkan laptop mati saat run. Kegagalan mentah tetap `1` dan durasi terukur tetap 448589 ms di [pipeline-failures.csv](./final/pipeline-failures.csv) dan [windows.csv](./final/windows.csv). [anomalies.csv](./final/anomalies.csv) menandai konteksnya dan memuat nilai analisis terpisah: kegagalan bersih 0 setelah putaran dikecualikan, estimasi durasi 375581.25 ms dari empat putaran K0/P=5 lain. Nilai estimasi bukan pengukuran dan tidak menimpa CSV mentah.

## Concurrent admission

18 putaran selesai (K1/K2 × concurrency 1/5/10 × 3 putaran), total 900 dry-run image sah. Semua 900 diizinkan; tidak ada penolakan image sah.

| Kondisi | Concurrency 1 | Concurrency 5 | Concurrency 10 |
|---|---:|---:|---:|
| K1, rata-rata durasi verifier per putaran | 5717.9 ms | 5101.3 ms | 5097.3 ms |
| K2, rata-rata durasi verifier per putaran | 5606.7 ms | 5080.4 ms | 5069.1 ms |

Percobaan pertama K2/C=1 putaran 1 mengalami dua error TLS `bad record MAC` dan timeout verifikasi; hasil parsial tidak dikomit. Putaran tersebut diulang dan hasil rerun yang sukses tersimpan di `admission.csv`. Catatan percobaan awal ada di [anomalies.csv](./final/anomalies.csv).

## Resource

- [resources.csv](./final/resources.csv): 396 baris (240 performa, 120 pipeline konkuren, 36 admission konkuren).
- [idle.csv](./final/idle.csv): baseline idle verifier K1/K2, masing-masing 300 detik.
- `agent_pod` berhasil diisi untuk 60/60 baris `performance.csv`.
- Ada warning yang perlu dipertimbangkan saat menafsirkan metrik: beberapa counter CPU belum memiliki sampel tepat di awal window sehingga collector memakai baseline nol; 12 window admission (concurrency 5/10) lebih pendek dari 3 interval scrape; dan enam window concurrency 10 tidak memiliki sampel CPU node. Warning rinci tetap tersedia di kolom `warning` pada `resources.csv`.
- Grafik perbandingan resource: [run performa](./final/resource-performance.png), [pipeline konkuren](./final/resource-concurrent-pipelines.png), dan [admission konkuren](./final/resource-concurrent-admission.png). Batang menunjukkan mean per window dan error bar simpangan baku; data kosong (misalnya container `imgsign` pada K0) tidak dianggap nol. Lihat bagian Resource comparison di [summary.md](./final/summary.md) sebelum menafsirkan hasil.

## Catatan implementasi dan cleanup

- `scripts/run-concurrent-pipelines.sh` sekarang menunggu setiap queue item dijadwalkan dan menyimpan nomor/URL build agar tidak membaca ulang queue item yang sudah dihapus Jenkins.
- `scripts/collect-resources.py` mengumpulkan metrik historis Prometheus dan baseline idle.
- `scripts/analyze.py` sudah kompatibel dengan Matplotlib 3.11 (`tick_labels`) dan menghormati `RESULTS_DIR`.
- Dataset final dan catatan anomali dipertahankan di `results/final/`. Dataset lama di luar folder tersebut akan dibersihkan setelah verifikasi akhir; laporan ini tetap dipertahankan.
