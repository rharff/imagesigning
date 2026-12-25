Konteks
Repo imgsign (Go) berisi Signer dan Verifier (validating admission webhook). Saya
menjalankan eksperimen skripsi dengan tiga kondisi: K0 (tanpa signing), K1 (ECDSA P-256),
K2 (ML-DSA-65), pada satu image (ghcr.io/rharff/user-service). Buat skrip pengujian
di folder scripts/ sesuai tugas yang saya berikan, satu tugas per langkah.

Aturan umum
- Bash dengan set -euo pipefail (analisis memakai Python 3). Alat yang boleh dipakai:
  kubectl, jq, curl, imgsign, podman atau docker. Jangan menambah dependensi lain.
- Semua parameter (URL dan kredensial Jenkins, nama job, namespace, selector Verifier,
  path kunci, digest LEGIT_K0, LEGIT_K1, LEGIT_K2) lewat scripts/config.env
  (sertakan config.env.example). Jangan commit rahasia.
- Jumlah ulangan dan tingkat konkurensi default sesuai tugas, tetapi bisa di-override
  lewat config.env agar bisa diuji kecil dulu.
- Semua waktu dalam epoch milidetik. Hasil ditulis ke results/ sebagai CSV berheader.
- Skrip bisa dilanjutkan: jika baris iterasi sudah ada di CSV, lewati.
- Tiap skrip punya --help. Jangan mengubah semantik Signer dan Verifier.

Tugas 0: lingkungan K0/K1/K2 (k8s/experiment/ dan scripts/setup-env.sh)
Namespace ns-k0 (tanpa webhook), ns-k1 (label imgsign-enforce=ecdsa), ns-k2 (label
imgsign-enforce=mldsa65). Dua instance Verifier (ecdsa dan mldsa65), masing-masing 1
replika dengan Secret kunci publik, Service, dan ValidatingWebhookConfiguration sendiri
yang namespaceSelector-nya hanya cocok dengan label masing-masing (failurePolicy Fail,
timeoutSeconds sesuai manifes yang ada). Ikuti cara TLS di k8s/README.md.

Tugas 1: scripts/prepare-security.sh
Dari image sah K1 dan K2 (LEGIT_K1, LEGIT_K2), buat varian lalu tulis semua referensi
digest ke results/security-images.env:
- S2: varian (FROM image sah + LABEL attack=s2) di-push tanpa tanda tangan.
- S3: varian (LABEL attack=s3) ditandatangani kunci penyerang (imgsign keygen) dengan
  algoritma yang sama dengan kondisinya, satu varian untuk K1 dan satu untuk K2.
- S4: varian (LABEL attack=s4) yang diberi tanda tangan image sah lewat
  imgsign copy-signature, satu varian untuk K1 dan satu untuk K2.
K0 memakai varian S2 untuk skenario S2 sampai S4.

Tugas 2: scripts/run-security.sh
Untuk kondisi K0, K1, K2, skenario S1 sampai S4, ulangan 1 sampai 10: terapkan manifes
Pod minimal dengan referensi digest di namespace kondisinya
(kubectl create --dry-run=server), nama Pod unik. S1 memakai image sah kondisinya.
Tulis security.csv: timestamp,condition,scenario,run,image_ref,result(allowed|denied),
reason,kubectl_ms. Ambil reason dari pesan penolakan setelah kata "rejected:" (kosong
jika diterima). Cetak ringkasan false negative dan false positive per kondisi.

Tugas 3: scripts/run-performance.sh
20 iterasi; urutan K0, K1, K2 diseimbangkan antar-iterasi. Per kondisi: picu job
Jenkins kondisi itu lewat API (curl -u user:token), tunggu selesai, lalu:
- ambil durasi tiap stage (termasuk stage bersarang) dan durasi total dalam milidetik
  dari wfapi/describe, serta waktu mulai dan selesai build;
- ambil IMAGE_REF dari consoleText (baris "IMAGE_REF set to:");
- terapkan Pod dengan IMAGE_REF di namespace kondisinya (kubectl create
  --dry-run=server), catat apply_ms, lalu ambil rata-rata duration_ms dari log keputusan
  Verifier untuk digest itu (kosong untuk K0);
- untuk K1 dan K2 jalankan imgsign verify-detail dan simpan ukuran artefak.
Keluaran: performance.csv (iteration,condition,build_number,image_ref,build_start_ms,
build_end_ms,pipeline_ms,apply_ms,admission_ms,decision), stages.csv format panjang
(iteration,condition,build_number,stage,duration_ms), size.csv (iteration,condition,
image_ref, tanda tangan mentah dan base64, ukuran file kunci publik, payload, manifest,
config, layer, index_bytes, total_artifact_bytes).

Tugas 4: scripts/run-concurrent-pipelines.sh
Untuk P = 3 dan 5, kondisi K0, K1, K2, 20 putaran dengan urutan kondisi dan P yang
diseimbangkan antar-putaran: picu P build serentak pada job kondisi
itu (periksa dan beri peringatan jika job tidak mengizinkan build paralel), tunggu semuanya
selesai, tambahkan stage tiap build ke stages.csv dan jendela waktu putaran ke windows.csv
(test,condition,level,round,start_ms,end_ms). Catat jumlah build yang gagal.

Tugas 5: scripts/run-concurrent-admission.sh
Untuk K1 dan K2, C = 1, 5, 10, 20 putaran dengan urutan kondisi dan C yang
diseimbangkan antar-putaran, 50 permintaan per putaran dengan paralelisme C
(xargs -P): kubectl create --dry-run=server untuk Pod sah (digest LEGIT dari config.env),
nama unik. Per permintaan tulis admission.csv (condition,level,round,request,start_ms,
end_ms,exit_code,decision,reason). Per putaran tambahkan jendela waktu ke windows.csv,
jumlah penolakan pada image sah, dan rata-rata duration_ms dari log Verifier pada jendela itu.

Tugas 6: scripts/analyze.py (pandas, scipy, matplotlib)
Baca CSV di results/. Per kondisi dan metrik (pipeline_ms, stage Sign, admission_ms,
apply_ms) hitung n, rata-rata, simpangan baku, median, dan persentil ke-95. Hitung
overhead relatif terhadap K0 ((X_K - X_K0) / X_K0 x 100%), selisih K1 vs K2, rasio ukuran
artefak K2/K1, dan uji Mann-Whitney U (K0 vs K1, K0 vs K2, K1 vs K2, alpha 5%). Tulis
results/summary.csv dan results/summary.md. Buat hanya grafik boxplot + swarm
untuk pipeline_ms, sign_ms, admission_ms, dan resource, dikelompokkan per metrik
di results/plots/boxplot-swarm/<metric>/.

Tugas 7: scripts/collect-resources.py
Ambil data CPU dan memori dari Prometheus HTTP API (PROM_URL di config.env, sumber
data yang sama dengan Grafana) dan tulis results/resources.csv.
Masukan: performance.csv dan windows.csv.
- Pipeline: ambil nama Pod agen dari consoleText Jenkins (baris "Running on <pod> in"),
  simpan di kolom agent_pod pada performance.csv. Per kontainer buildah, imgsign, dan
  seluruh Pod: cpu_seconds = selisih container_cpu_usage_seconds_total antara
  build_start dan build_end (dua instant query), mem_peak_mib = max_over_time dari
  container_memory_working_set_bytes pada rentang build.
- Verifier (windows.csv, test=admission): cpu_seconds_total dari selisih counter,
  dikurangi laju idle x durasi jendela, lalu bagi jumlah permintaan. Ukur idle sekali per
  kondisi (5 menit tanpa beban) ke results/idle.csv. Catat memori puncak dan memori idle.
- Node: puncak CPU dan memori terpakai pada jendela dari node exporter.
- Semua query berupa template di config.env (label namespace dan container bisa saya
  sesuaikan). SCRAPE_INTERVAL_S juga di config.env. Beri peringatan di kolom warning jika
  durasi jendela kurang dari 3 kali interval scrape.
- Keluaran: resources.csv (test,condition,level,round_or_iteration,component,
  cpu_seconds,mem_peak_mib,window_s,warning).

Tugas 8: flag --stats pada imgsign sign
Jika --stats aktif, setelah selesai cetak satu baris JSON ke stderr: cpu_user_ms,
cpu_sys_ms, dan max_rss_kb dari syscall.Getrusage(RUSAGE_SELF). Stdout dan perilaku
penandatanganan tidak boleh berubah. Sertakan uji unit. go vet dan go test harus lulus.
Tambahkan --stats pada stage Sign di Jenkinsfile.k1 dan Jenkinsfile.k2.

Keluaran akhir: ringkasan skrip dan urutan menjalankannya.