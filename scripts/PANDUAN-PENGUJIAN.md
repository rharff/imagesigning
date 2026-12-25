# Panduan Menjalankan Eksperimen Image Signing

Panduan ini menjelaskan cara menjalankan eksperimen K0/K1/K2 dari awal sampai
analisis. Jalankan perintah dari root repository. Untuk setiap run baru, gunakan
direktori hasil yang baru agar data sebelumnya tidak tertimpa.
Contoh hasil run terdahulu ada di [laporan progres](../results/progress.md).

## 1. Prasyarat

Pastikan tersedia:

- K3s/Kubernetes aktif dan `kubectl` mengarah ke cluster yang benar.
- `imgsign`, `jq`, `curl`, `openssl`, dan `python3`.
- `podman` atau `docker` untuk membuat image uji.
- Jenkins dan tiga job pipeline K0/K1/K2 dapat diakses dari komputer ini.
- Prometheus dapat diakses dari komputer ini.
- Image K0/K1/K2 sudah di-push; image K1/K2 sudah ditandatangani.
- Pasangan key ECDSA dan ML-DSA-65 tersedia dan cocok dengan signature image.

Periksa cluster dan Python:

```bash
kubectl config current-context
kubectl get nodes
python3 -c 'import pandas, scipy, matplotlib'
```

Jika modul Python belum tersedia, siapkan environment Python terpisah lalu
pasang `pandas`, `scipy`, dan `matplotlib` di environment tersebut. Jangan
menyimpan credential ke dalam dokumentasi atau Git.

## 2. Buat dan isi konfigurasi

Salin template jika `scripts/config.env` belum ada:

```bash
cp scripts/config.env.example scripts/config.env
```

Isi `scripts/config.env` secara lokal. Jangan commit file tersebut. Pastikan:

- `JENKINS_URL`, `JENKINS_USER`, `JENKINS_TOKEN`, dan nama job K0/K1/K2 benar.
- `JENKINSFILE_REPO_URL` dan `JENKINSFILE_BRANCH` menunjuk ke Jenkinsfile yang
  sesuai.
- `PROM_URL` dapat dijangkau dari komputer yang menjalankan collector.
  Gunakan URL API Prometheus yang sama dengan datasource Grafana, bukan URL
  halaman Grafana.
- `LEGIT_K0`, `LEGIT_K1`, dan `LEGIT_K2` berisi referensi digest
  `repository@sha256:...`; image K1/K2 harus mempunyai signature yang valid.
- Path public/private key di konfigurasi benar dan pasangan key cocok.
- Credential registry dan `POD_IMAGE_PULL_SECRET` diisi bila registry private
  dan cluster memerlukannya.

Nilai default eksperimen adalah 10 ulangan keamanan, 20 iterasi performa,
pipeline konkuren P=3 dan P=5 selama 20 putaran, serta admission konkuren C=1/5/10
selama 20 putaran dengan 50 request per putaran. Semua nilai ini dapat diubah di
`config.env`.

## 3. Pilih direktori hasil run

Gunakan terminal yang sama untuk seluruh tahapan agar `RESULTS_DIR` tetap
terpasang:

```bash
export RESULTS_DIR="results/run-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$RESULTS_DIR"
printf 'Hasil run ini: %s\n' "$RESULTS_DIR"
```

Semua skrip di bawah membaca variabel `RESULTS_DIR`. Jika variabel ini tidak
disetel, skrip menulis ke `results/`. Jangan arahkan run baru ke folder hasil
lama atau `results/final/`.

## 4. Siapkan lingkungan (hanya bila diperlukan)

Jika namespace, verifier, dan webhook belum terpasang atau konfigurasi key/TLS
berubah:

```bash
bash scripts/setup-env.sh
```

Perintah ini membuat atau memperbarui namespace K0/K1/K2, verifier, Service,
Secret, dan ValidatingWebhookConfiguration. Pastikan `kubectl` menunjuk ke
cluster yang memang ingin diubah. Untuk memeriksa lingkungan yang sudah ada:

```bash
kubectl get namespaces ns-k0 ns-k1 ns-k2 security
kubectl -n security get deployments,services
kubectl get validatingwebhookconfigurations
```

Jika job Jenkins belum dibuat atau konfigurasi SCM job berubah:

```bash
bash scripts/setup-jenkins-jobs.sh
```

Skrip ini membuat/memperbarui job, tetapi tidak menjalankan build. Setelahnya
pastikan credential Jenkins untuk checkout, push image, dan signing sudah
disiapkan. Job harus mengizinkan concurrent build; skrip pipeline konkuren
memeriksanya sebelum mulai.

## 5. Siapkan image skenario keamanan

Jalankan setelah digest image sah K1/K2 sudah benar di `config.env`:

```bash
bash scripts/prepare-security.sh
```

Skrip membuat varian S2 (tanpa signature), S3 (signature key penyerang), dan S4
(signature image sah disalin ke image yang dimodifikasi). Digest disimpan di
`$RESULTS_DIR/security-images.env`; `run-security.sh` membacanya otomatis.
Perintah ini melakukan build dan push image ke registry.

## 6. Jalankan tes

Jalankan berurutan dan tunggu tiap skrip selesai sebelum melanjutkan:

```bash
bash scripts/run-security.sh
bash scripts/run-performance.sh
bash scripts/run-concurrent-pipelines.sh
bash scripts/run-concurrent-admission.sh
```

- **Security**: server-side dry-run untuk K0/K1/K2 dan skenario S1–S4. Tidak
  membuat Pod eksperimen.
- **Performance**: menjalankan Jenkins job K0/K1/K2 berurutan, mengukur pipeline,
  apply, stage, dan ukuran artefak. Default menghasilkan 20 build per kondisi
  (60 build keseluruhan); urutan kondisi diseimbangkan antar-iterasi.
- **Concurrent pipelines**: memicu Jenkins build serentak. Pada default penuh
  ada 120 putaran dan 480 build; prosesnya dapat lama. Urutan kondisi dan level
  diseimbangkan antar-putaran untuk mengurangi bias akibat perubahan beban cluster.
  Biarkan Jenkins, cluster, koneksi jaringan, dan komputer tetap aktif.
- **Concurrent admission**: mengirim 6.000 server-side dry-run pada default penuh
  (120 putaran terukur; 50 request per putaran). Urutan kondisi dan level
  diseimbangkan antar-putaran.
  Sebelum pengukuran, skrip menjalankan satu gelombang warm-up per kombinasi
  kondisi dan C (jumlah request warm-up sama dengan C). Default menambah 32
  request warm-up, dicatat terpisah di `admission-warmup.csv` dan tidak masuk
  ke metrik atau jumlah 6.000 request pengukuran. Tidak membuat Pod permanen.

Unit observasi untuk durasi putaran pipeline dan resource admission adalah satu
putaran, bukan setiap build/request di dalamnya. Dengan 20 putaran, setiap
kondisi/level memiliki 20 observasi putaran. Admission juga menghasilkan 1.000
request per kondisi/level, tetapi 50 request dalam satu putaran bukan 50
observasi putaran terpisah. Putaran berulang pada cluster yang sama mungkin
masih dipengaruhi perubahan waktu/beban; penyeimbangan urutan membantu
mengurangi bias tersebut. Jumlah 20 memperbesar dan menyeimbangkan data
dibanding skenario lama, tetapi bukan jaminan formal bahwa sampel cukup untuk
mendeteksi setiap kemungkinan selisih.

Sebelum mulai, `--help` tersedia pada skrip shell dan skrip Python:

```bash
bash scripts/run-security.sh --help
python3 scripts/collect-resources.py --help
python3 scripts/analyze.py --help
```

## 7. Kumpulkan resource dan analisis

Setelah semua workload selesai, jalankan collector. Pastikan tidak ada eksperimen
lain yang sedang membebani verifier saat baseline idle diukur:

```bash
RESULTS_DIR="$RESULTS_DIR" python3 scripts/collect-resources.py
```

Collector mengambil metrik historis dari Prometheus, mengisi kolom `agent_pod`
di `performance.csv`, dan mengukur baseline idle K1/K2 selama masing-masing
300 detik bila belum tersedia. Periksa kolom `warning` di `resources.csv`;
warning dapat menunjukkan sampel CPU awal yang tidak ada, window lebih pendek
dari tiga interval scrape, atau metrik node yang tidak tersedia.

Buat ringkasan statistik dan grafik setelah collector selesai:

```bash
RESULTS_DIR="$RESULTS_DIR" python3 scripts/analyze.py
```

Analyzer hanya membuat grafik boxplot + swarm di `plots/boxplot-swarm/`,
dikelompokkan lagi per metrik. CSV dan ringkasan tetap di folder hasil utama.

## 8. Periksa kelengkapan hasil

Pada nilai default dan run tanpa interupsi, jumlah baris data yang diharapkan:

| File | Baris data |
|---|---:|
| `security.csv` | 120 |
| `performance.csv` | 60 |
| `size.csv` | 40 |
| `pipeline-failures.csv` | 120 |
| `windows.csv` | 240 (120 pipeline + 120 admission) |
| `admission.csv` | 6.000 |
| `admission-warmup.csv` | 32 (request warm-up; terpisah dari pengukuran) |
| `admission-rounds.csv` | 120 |
| `resources.csv` | 960 |
| `idle.csv` | 2 |

Angka tersebut tidak termasuk header dan berubah jika jumlah ulangan dikurangi.
Untuk pipeline konkuren, pastikan tiap putaran memiliki jumlah Jenkins build
unik yang sama dengan P (3 atau 5); `stages.csv` memakai label
`cp<P>-round<R>-build<N>`. Jangan menganggap satu baris failure berarti build
berhasil—periksa status Jenkins dan catat anomali secara terpisah.

`decision=not_applicable` untuk K0 di `performance.csv` adalah nilai yang
diharapkan: K0 tidak memakai verifier sehingga tidak memiliki keputusan atau
durasi internal admission.

## 9. Jika proses terhenti

- Jangan mengedit CSV saat skrip masih berjalan.
- Gunakan `RESULTS_DIR` yang sama untuk melanjutkan run yang terhenti; skrip
  melewati iterasi/putaran yang sudah tercatat. Periksa Jenkins terlebih dahulu
  untuk memastikan tidak ada build lama yang masih berjalan.
- Warm-up dicatat per request di `admission-warmup.csv`. Jika pengukuran suatu
  kondisi/C sudah dimulai sebelum warm-up tercatat (misalnya melanjutkan data
  lama), skrip tidak menjalankan warm-up terlambat dan memberi peringatan.
- Jika terjadi error Kubernetes/Jenkins/Prometheus, simpan pesan error dan
  tandai percobaannya sebagai anomali. Jangan mengubah hasil mentah menjadi
  sukses atau mengganti durasi terukur; estimasi harus dicatat terpisah dan
  diberi label.
- Untuk eksperimen baru yang independen, pilih `RESULTS_DIR` baru. Jangan
  menghapus `results/final/` atau folder run sebelum hasilnya divalidasi dan
  dicadangkan.

## Batas cakupan

Panduan ini mencakup alur eksperimen dan pengumpulan data Tugas 0–7. Tugas 8
(`imgsign sign --stats`) adalah instrumentasi CLI terpisah dan bukan bagian dari
urutan pengujian di atas.
