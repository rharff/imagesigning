Berdasarkan hasil tinjauan terhadap draf Bab 4 dan output `summary.md`, terdapat beberapa masalah pada skrip analisis data, perhitungan statistik, dan kelengkapan data pengujian. Lakukan perbaikan dan penarikan data berikut pada repositori ini:

1. **Pisahkan `sign_ms` berdasarkan skenario dan tingkat konkurensi (`P`):**
   - Saat ini `sign_ms` memiliki `n = 60` per kondisi karena mencampur 20 sekuensial, 15 (`P = 3`), dan 25 (`P = 5`).
   - Ubah skrip analisis dan pembuatan *boxplot* agar memisahkan statistik `sign_ms` per jenis pengujian dan per tingkat `P`.

2. **Audit jumlah data `admission_ms` (`n = 29` vs `20`):**
   - Cari penyebab mengapa `admission_ms` memiliki `n = 29` per kondisi, bukan `20` (misalnya duplikasi entri log atau sisa run sebelumnya). Perbaiki skrip *parsing* agar hanya menghitung data yang valid dan laporkan jumlah `n` sebenarnya.

3. **Perbaiki pelaporan `apply_ms`:**
   - Hapus/ganti persentase overhead `2.516%` di ringkasan hasil karena pembandingnya hanya ~250 ms. Laporkan dalam bentuk selisih absolut (+6,3 detik untuk K1 dan +6,0 detik untuk K2).

4. **Terapkan koreksi uji berganda (*multiple testing correction*):**
   - Terapkan koreksi Holm atau Bonferroni pada seluruh nilai *p-value* di analisis statistik (termasuk K1 vs K2 pada `apply_ms` yang sebelumnya `p = 0,0215`).

5. **Verifikasi satuan sumber daya pada uji konkurensi:**
   - Periksa skrip agregasi `resources.csv` dan grafik sumber daya konkurensi (CPU `imgsign` dan memori puncak `buildah`). Pastikan apakah nilainya merupakan total per ronde atau rata-rata per Pod. Jika masih total per ronde, bagi dengan `P` atau perjelas satuannya di output ringkasan/label grafik.

6. **Tindak lanjuti 294 baris peringatan di `resources.csv` & memori `imgsign`:**
   - Periksa konfigurasi *scrape interval* Prometheus di repositori ini dan sebutkan nilainya.
   - Cek 294 baris peringatan pada `resources.csv` (kemungkinan berasal dari putaran admission `C = 10` yang berlangsung < 3 kali *scrape interval*). Filter baris yang tidak valid tersebut, hitung ulang, dan laporkan nilai `n` yang tersisa.

7. **Ekstrak data yang belum ada di `summary.md`:**
   - Tarik dan tampilkan ringkasan dari file CSV masing-masing untuk:
     - Hasil pengujian keamanan (S1 sampai S4).
     - Latensi dan jumlah *timeout* pada uji konkurensi *admission*.
     - Nilai `sign_ms` per tingkat `P`.

8. **Rincian waktu Verifier (opsional jika perlu *microbenchmark*):**
   - Cek apakah log Verifier sudah menyimpan rincian waktu per tahap (komunikasi GHCR vs verifikasi kriptografi). Jika belum, buatkan/tambahkan `testing.B` *microbenchmark* di Go untuk fungsi `sign` dan `verify` (ECDSA vs ML-DSA) agar perbedaan performa kriptografi murni bisa diukur terpisah dari latensi jaringan.