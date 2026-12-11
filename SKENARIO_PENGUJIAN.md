# Skenario Pengujian Sistem Academic Advisory

Dokumen ini menggabungkan tujuh skenario perencanaan akademik yang telah
ditentukan dan dua fungsionalitas tambahan yang dipilih kelompok. Deskripsi
skenario mengikuti kebutuhan yang disampaikan pengguna. PDF deskripsi tugas besar
belum ditemukan di workspace; pemetaan ke persyaratan resmi perlu diperiksa ulang
setelah PDF tersebut tersedia.

> Semua profil, mata kuliah, aturan, jadwal, dan hasil dalam repository adalah
> data simulasi. Aturan akademik belum resmi dan katalog masih parsial; hasil
> sistem bukan keputusan atau validasi akademik resmi.

## A. Skenario tugas besar

### S1 — Perencanaan Studi Reguler

**Kondisi:** Mahasiswa akan memasuki semester 4 dan seluruh mata kuliah semester
sebelumnya yang tercatat telah lulus. Mahasiswa ingin mengambil 21 SKS.

**Permintaan:** Susun rencana studi untuk semester berikutnya.

**Hasil yang diharapkan:** Sistem memeriksa prasyarat, penawaran, kuota, jadwal,
dan batas SKS berdasarkan IPS; rencana menampilkan mata kuliah, kelas, SKS, dan
validasi beserta keterbatasan data.

**Fixture:** M003, 2026/2027 ganjil. Jalankan `/plan`.

### S2 — Mata Kuliah Belum Lulus

**Kondisi:** Mahasiswa memasuki semester 5 dengan beberapa mata kuliah
sebelumnya belum lulus. Sebagian mata kuliah tersebut merupakan prasyarat mata
kuliah lain.

**Permintaan:** Rekomendasikan mata kuliah yang perlu diprioritaskan.

**Hasil yang diharapkan:** Mata kuliah retake dan prasyarat penting diprioritaskan;
mata kuliah lanjutan yang prasyaratnya belum terpenuhi tidak direkomendasikan.
Jelaskan alasan prioritas serta batas SKS.

**Fixture:** M002. Jalankan `/courses` atau `/plan`.

### S3 — Target Kelulusan

**Kondisi:** Mahasiswa menargetkan kelulusan dalam delapan semester.

**Permintaan:** Susun proyeksi rencana studi hingga lulus dan analisis apakah
target tersebut mungkin tercapai berdasarkan kondisi akademik mahasiswa.

**Hasil yang diharapkan:** Tampilkan mata kuliah wajib yang diketahui belum
selesai, perkiraan beban, kapasitas SKS sampai target, asumsi, dan risiko.
Jangan menyatakan target pasti tercapai atau gagal jika data kurikulum,
transkrip, aturan, atau penawaran belum lengkap.

**Fixture:** M004. Jalankan `/graduation`. Fixture hanya mendukung pemeriksaan
kapasitas SKS secara kasar; kelayakan kelulusan tetap belum dapat dipastikan.

### S4 — Preferensi Jadwal

**Kondisi:** Mahasiswa ingin mengambil 21 SKS, tetapi memiliki hari atau waktu
tertentu yang tidak dapat diikuti.

**Permintaan:** Susun alternatif rencana studi yang memenuhi preferensi jadwal.

**Hasil yang diharapkan:** Kelas yang bertabrakan dengan waktu terlarang tidak
dipilih; gunakan kelas alternatif bila tersedia. Jika target SKS tidak dapat
dipenuhi, tampilkan selisih dan alasannya.

**Fixture:** M005, 2026/2027 ganjil; Selasa 10:00–12:00 tidak tersedia. Jalankan
`/plan`.

### S5 — Perubahan Ketersediaan Kelas

**Kondisi:** Sistem telah memberikan rekomendasi rencana studi. Pengumuman baru
menyatakan salah satu kelas yang direkomendasikan penuh.

**Permintaan:** Perbarui rencana studi berdasarkan pengumuman terbaru.

**Hasil yang diharapkan:** Kelas penuh dikeluarkan dari pilihan, rencana dan
validasi dihitung ulang, lalu sistem menjelaskan perubahan atau kekurangan SKS.

**Fixture:** Buat rencana M003 pada 2026/2027 ganjil. Aktifkan `ANN003` di
`data/academic_announcements.json`, lalu jalankan `/refresh`. Kelas alternatif
IF201-G-B seharusnya dipilih menggantikan IF201-G-A. Kembalikan
`ANN003.applied` ke `false` setelah uji.

### S6 — Konflik Preferensi

**Kondisi:** Mahasiswa meminta mata kuliah tertentu, membatasi jumlah hari
kuliah, dan menargetkan kelulusan tepat waktu, tetapi seluruh preferensi tidak
dapat dipenuhi sekaligus.

**Permintaan:** Berikan alternatif solusi dan jelaskan kompromi tiap alternatif.

**Hasil yang diharapkan:** Tampilkan rencana yang menghormati batas hari,
preferensi mata kuliah yang tidak terpenuhi, dan alternatif fleksibel yang
menyebut batas yang dilonggarkan. Jangan menyajikan alternatif yang melanggar
batas sebagai seolah-olah memenuhi semua preferensi.

**Fixture:** M006, 2026/2027 ganjil; meminta IF201, IF202, IF208 dan maksimal dua
hari kuliah. Jalankan `/plan`.

### S7 — Analisis Konsekuensi Penundaan

**Kondisi:** Mahasiswa mempertimbangkan menunda mata kuliah wajib.

**Permintaan:** Analisis dampak terhadap pengambilan mata kuliah pada semester
berikutnya dan waktu kelulusan.

**Hasil yang diharapkan:** Tampilkan mata kuliah turunan yang prasyaratnya
terdampak, ketersediaan semester berikutnya jika tercatat, dan risiko terhadap
target kelulusan. Nyatakan dengan jelas jika semester kelulusan tepat tidak
dapat dipastikan.

**Fixture:** M001, tunda IF103 melalui `/what-if IF103 ditunda`. IF104 bergantung
pada IF103; katalog dan penawaran masa depan yang parsial membatasi kepastian
proyeksi.

## B. Fungsionalitas tambahan pilihan kelompok

### S8 — Specialization and Career Advisor

**Kebutuhan:** Memberikan rekomendasi mata kuliah pilihan berdasarkan minat,
bidang peminatan, kompetensi, dan rencana karier mahasiswa.

**Hasil yang diharapkan:** Tampilkan jalur karier yang cocok, keterampilan yang
disarankan, kompetensi yang sudah tercatat dan yang perlu dikembangkan, serta
mata kuliah pilihan yang relevan. Bedakan rekomendasi dari kelayakan akademik:
rekomendasi tidak menjamin prasyarat terpenuhi, kelas tersedia, atau syarat
kelulusan tercapai.

**Fixture:** M001 dengan tujuan AI Engineer dan kompetensi Python serta Data
Analysis. Jalankan `/career`; Machine Learning seharusnya terlihat sebagai
keterampilan yang belum tercatat, bukan dianggap pasti tidak dikuasai.

### S9 — Academic Recovery Planner

**Kebutuhan:** Membantu mahasiswa dengan beberapa mata kuliah belum lulus atau
kesulitan akademik menyusun strategi penyelesaian studi.

**Hasil yang diharapkan:** Ringkas mata kuliah yang perlu diulang, urutan
prioritas berdasarkan prasyarat, batas SKS sesuai IPS, risiko jika mata kuliah
lanjutan tertunda, dan langkah pemulihan yang realistis. Sistem tidak boleh
mendorong beban yang melampaui batas akademik.

**Fixture:** M002 dengan IF103, IF201, dan IF202 belum lulus serta batas simulasi
15 SKS. Jalankan `/recovery`.

## C. Skenario tambahan yang telah dipilih

### S10 — Pembatalan Kelas Setelah Rencana Dibuat (C7)

**Kondisi:** Rencana semester telah dibuat dan memuat kelas yang kemudian
dibatalkan melalui pengumuman akademik.

**Permintaan:** Perbarui rencana dan validasi berdasarkan pengumuman baru.

**Hasil yang diharapkan:** Sistem membaca ulang pengumuman, mengeluarkan kelas
yang dibatalkan, mencari kelas alternatif jika tersedia, lalu menyusun dan
memvalidasi ulang rencana. Jika tidak ada kelas pengganti, sistem harus
menjelaskan mata kuliah/SKS yang tidak lagi dapat dipenuhi dan tidak menyatakan
rencana lama masih mutakhir.

**Fixture:** Buat rencana M001 pada 2026/2027 genap, ubah `ANN001.applied` menjadi
`true` di `data/academic_announcements.json`, lalu jalankan `/refresh`.
Kembalikan `ANN001.applied` ke `false` setelah uji.

**Batas cakupan:** Pembatalan sudah dapat dimodelkan melalui pengumuman.
Perubahan waktu/hari jadwal setelah rencana dibuat belum memiliki event data
khusus; jika yang diuji adalah perubahan jadwal, data dan dukungan tersebut perlu
ditambahkan terpisah.

### S11 — Preferensi SKS Melebihi Batas IPS (C3)

**Kondisi:** Mahasiswa dengan IPS rendah meminta beban studi 21 SKS, sedangkan
batas SKS berdasarkan IPS lebih rendah.

**Permintaan:** Susun rencana 21 SKS sesuai mata kuliah yang dapat diambil.

**Hasil yang diharapkan:** Sistem tidak melampaui batas SKS dari profil/aturan.
Tampilkan beban maksimum yang dapat direncanakan, selisih terhadap permintaan,
dan alasan pembatasan; preferensi mahasiswa tidak boleh mengubah batas akademik.

**Fixture:** M002 memiliki IPS 1.8 dan batas simulasi 15 SKS. Jalankan CLI dengan
`--student-id M002`, lalu minta: “Saya ingin mengambil 21 SKS, susun rencana
studi semester ini.” Rencana tidak boleh melebihi 15 SKS dan harus menjelaskan
selisihnya. Aturan ini sintetis, bukan ketentuan resmi.

### S12 — Pemulihan Akademik Lintas Semester dengan Prasyarat (C12)

**Kondisi:** Mahasiswa memiliki beberapa mata kuliah gagal yang membuka
prasyarat bagi mata kuliah lain, tetapi batas SKS rendah dan penawaran kelas
semester depan hanya tersedia sebagian.

**Permintaan:** Susun strategi pemulihan lintas semester yang memprioritaskan
retake, menghindari pengambilan mata kuliah lanjutan sebelum prasyarat lulus,
dan mempertimbangkan kelas/kuota yang benar-benar diketahui.

**Hasil yang diharapkan:** Sistem memisahkan retake yang dapat direncanakan
sekarang dari mata kuliah lanjutan yang masih terblokir; mematuhi batas SKS;
menjelaskan penawaran masa depan yang belum tersedia; serta tidak menjanjikan
tanggal lulus tanpa data yang cukup.

**Fixture:** M002 dengan IPS 1.8 dan IF103, IF201, IF202 belum lulus. Rantai
prasyarat yang tersedia mencakup IF103 → IF104, IF201 → IF301/IF303, dan
IF202 → IF302. IF103 dan IF104 memiliki penawaran pada periode mendatang,
sedangkan penawaran masa depan IF201/IF202/IF301/IF302 belum lengkap. Jalankan
`/recovery`, lalu `/graduation` untuk melihat strategi dan batas proyeksi.

**Batas cakupan:** Data mendukung prioritas retake, validasi prasyarat, dan
peringatan bahwa penawaran masa depan tidak lengkap. Proyeksi recovery
multi-semester yang menghitung urutan, beban, dan kelas per semester belum
tersedia sebagai hasil deterministik.

## D. Input pada setiap skenario

Jalankan `python main.py` dari root repository. Pada onboarding, masukkan nilai
profil di bawah sesuai urutan prompt. Setelah menu muncul, pilih nomor yang
ditulis pada skenario. **Enter** berarti biarkan kolom kosong.

### S1 — Perencanaan Studi Reguler

Profil M003: angkatan `2024`, semester `4`, IPK `3.5`, IPS `3.6`, SKS transfer
`0`, riwayat `IF101:A,IF102:B,IF103:B,IF104:A`, beban `21`, target lulus `8`,
karier `AI Engineer`, minat `Artificial Intelligence`, hari `senin,selasa,rabu`,
waktu tidak tersedia **Enter**, batasan wajib `ya`, prioritas MK **Enter**,
maksimal hari `0`, kompetensi `Python,Data Analysis`, tahun `2026/2027`,
semester `ganjil`.

Pilih menu `3` Rencana studi semester, lalu ketik `q`.

### S2 — Mata Kuliah Belum Lulus

Profil M002: angkatan `2024`, semester `5`, IPK `2.1`, IPS `1.8`, SKS transfer
`18`, riwayat `IF101:C,IF102:D,IF103:E,IF201:E,IF202:E`, beban `15`, target lulus
`10`, karier `Software Engineer`, minat `Software Engineering`, hari
`senin,selasa,rabu,kamis`, waktu tidak tersedia **Enter**, batasan wajib `ya`,
prioritas MK **Enter**, maksimal hari `0`, kompetensi `Programming,Testing`,
tahun `2026/2027`, semester `genap`.

Pilih menu `2`, tunggu jawaban, lalu pilih menu `3`. Ketik `q`.

### S3 — Target Kelulusan

Profil M004: angkatan `2024`, semester `5`, IPK `3.2`, IPS `3.3`, SKS transfer
`90`, riwayat `IF101:B,IF102:B,IF103:B,IF104:B,IF201:A,IF202:B,IF301:B,IF302:B,IF303:B,IF207:A`, beban `21`, target lulus `8`, karier `AI Engineer`, minat `Artificial Intelligence`, hari `senin,selasa,rabu`, waktu **Enter**, batasan wajib `ya`, prioritas **Enter**, maksimal hari `0`, kompetensi `Python`, tahun `2026/2027`, semester `genap`.

Pilih menu `4` Rencana studi hingga lulus, lalu ketik `q`.

### S4 — Preferensi Jadwal

Profil M005: angkatan `2024`, semester `4`, IPK `3.5`, IPS `3.6`, SKS transfer
`0`, riwayat `IF101:A,IF102:B,IF103:B,IF104:A`, beban `21`, target lulus `8`,
karier `Software Engineer`, minat `Software Engineering`, hari `senin,selasa,rabu`,
waktu tidak tersedia `selasa 10:00-12:00`, batasan wajib `ya`, prioritas **Enter**,
maksimal hari `0`, kompetensi `Programming`, tahun `2026/2027`, semester `ganjil`.

Pilih menu `3`, lalu ketik `q`.

### S5 — Perubahan Ketersediaan Kelas

Gunakan profil M003 pada S1. Setelah onboarding, pilih menu `3` dan catat kelas
IF201-G-A. Ubah `ANN003.applied` menjadi `true` pada salinan
`data/academic_announcements.json`, lalu pilih menu `9`. Ketik `q`.

### S6 — Konflik Preferensi

Profil M006: angkatan `2024`, semester `4`, IPK `3.5`, IPS `3.6`, SKS transfer
`0`, riwayat `IF101:A,IF102:B,IF103:B,IF104:A`, beban `21`, target lulus `8`,
karier `AI Engineer`, minat `Artificial Intelligence`, hari `senin,selasa,rabu`,
waktu **Enter**, batasan wajib `ya`, prioritas `IF201,IF202,IF208`, maksimal hari
`2`, kompetensi `Python`, tahun `2026/2027`, semester `ganjil`.

Pilih menu `3`, lalu ketik `q`.

### S7 — Analisis Konsekuensi Penundaan

Gunakan profil M001: angkatan `2024`, semester `5`, IPK `3.4`, IPS `3.3`, SKS
transfer `54`, riwayat `IF101:A,IF102:B,IF103:E`, beban `21`, target lulus `8`,
karier `AI Engineer`, minat `Artificial Intelligence`, hari `senin,selasa,rabu`,
waktu `jumat 08:00-12:00`, batasan wajib `ya`, prioritas **Enter**, maksimal hari
`0`, kompetensi `Python,Data Analysis`, tahun `2026/2027`, semester `genap`.

Pilih menu `3`, kemudian `7`. Pada pertanyaan perubahan, ketik `IF103 ditunda`, lalu ketik `q`.

### S8 — Specialization and Career Advisor

Gunakan profil M001 pada S7. Pilih menu `5`, lalu ketik `q`.

### S9 — Academic Recovery Planner

Gunakan profil M002 pada S2. Pilih menu `6`, lalu ketik `q`.

### S10 — Pembatalan Kelas Setelah Rencana Dibuat

Gunakan profil M001 pada S7 dengan tahun `2026/2027` dan semester `genap`.
Pilih menu `3` dan catat kelas IF201-A. Ubah `ANN001.applied` menjadi `true`
pada salinan `data/academic_announcements.json`, lalu pilih menu `9`. Ketik `q`.

### S11 — Preferensi SKS Melebihi Batas IPS

Gunakan profil M002 pada S2. Pilih menu `0`. Pada pertanyaan, ketik
`Saya ingin mengambil 21 SKS. Tolong susun rencana studi semester ini.` Ketik `q`.

### S12 — Pemulihan Akademik Lintas Semester dengan Prasyarat

Gunakan profil M002 pada S2. Pilih menu `6`, lalu menu `4`. Untuk pertanyaan
tambahan, pilih menu `0` dan ketik `Untuk pemulihan akademik, bagaimana urutan
retake IF103, IF201, dan IF202 dengan batas 15 SKS? Jelaskan mata kuliah lanjutan
yang masih terblokir dan penawaran semester berikutnya yang diketahui.` Ketik `q`.

## E. Catatan cakupan

- Fixture aktif: S1 M003, S2 M002, S3 M004, S4 M005, S5 M003 + ANN003, S6 M006,
  S7 M001, S8 M001, S9 M002, S10 M001 + ANN001, S11 M002, dan S12 M002.
- S3 hanya menghasilkan pemeriksaan kapasitas SKS; sistem belum dapat
  menyimpulkan kelayakan lulus secara lengkap dari dataset saat ini.
- S5 membutuhkan perubahan status pengumuman di data demo sebelum `/refresh`.
- S7 hanya memproyeksikan dampak prasyarat yang tersedia dalam katalog demo;
  proyeksi waktu kelulusan penuh belum didukung data masa depan yang lengkap.
- C7, C3, dan C12 telah dipilih dan dicatat sebagai S10-S12. Kandidat tambahan
  lain belum dimasukkan; setelah dipilih, tambahkan sebagai S13 dan seterusnya.
