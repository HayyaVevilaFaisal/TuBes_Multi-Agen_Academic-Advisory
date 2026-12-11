# Data simulasi Kelompok 9

Folder `data/` berisi sembilan file sumber JSON dan satu file rencana validasi demo. Nama kunci utama (`student_id`, `course_code`, `class_id`, `curriculum_id`) selaras dengan `schemas.py`. Semua isi adalah simulasi, bukan data/peraturan resmi UNPAR.

## Kesesuaian dengan mocks
- `M001`: semester 5, IPK 3.4, IPS 3.3, SKS lulus 60, `max_sks=21`.
- `M002`: profil sintetis pemulihan akademik, IPS 1.8 (batas simulasi 15 SKS), dan tiga mata kuliah belum lulus.
- `M003`: mahasiswa semester 4 dengan seluruh mata kuliah terdahulu yang tercatat lulus; penawaran semester ganjil dirancang untuk rencana 21 SKS.
- `M004`: mahasiswa dengan target lulus semester 8 dan 120 SKS simulasi; proyeksi hanya memberi pemeriksaan kapasitas SKS, bukan kepastian kelulusan.
- `M005`: profil semester 4 dengan batas waktu Selasa 08:00-10:00 untuk menguji alternatif kelas.
- `M006`: profil semester 4 yang meminta IF201, IF202, dan IF208 sekaligus membatasi kuliah maksimal dua hari; rencana alternatif dapat melonggarkan batas hari.
- `IF101` dan `IF102` lulus untuk `M001`, sedangkan `IF103` belum lulus dan tersedia untuk diulang. `IF104` mensyaratkan `IF103`; `IF301` mensyaratkan `IF201`.
- `IF201-A` 5 kursi tersedia (40-35), Senin 08:00-09:40; `IF202-A` 10 kursi (30-20), Selasa 10:00-11:40. Keduanya sesuai `PLAN001` 6 SKS.
- `IF204-A` penuh, `IF205-A` dibatalkan oleh ANN002, dan jadwal IF206-A bertumpang tindih dengan IF207-A. IF207-B adalah alternatif jadwal yang tidak bentrok.
- ANN001 tetap **skenario belum diterapkan**. ANN002 adalah pembatalan sintetis aktif yang sengaja dipakai untuk demo kelas batal.
- ANN003 adalah pengumuman kelas penuh untuk IF201-G-A pada 2026/2027 ganjil dan default-nya belum diterapkan. Untuk menguji refresh S5, buat rencana untuk M003, ubah `ANN003.applied` menjadi `true` di `academic_announcements.json`, lalu minta `/refresh`. Kembalikan ke `false` setelah uji agar fixture awal tetap netral.
- IF103 tersedia kembali pada 2027/2028 ganjil dan IF104 pada 2027/2028 genap untuk menguji dampak penundaan prasyarat. Data masa depan lainnya tetap tidak lengkap.
- `demo_validation_scenarios.json` menyimpan rencana sintetis untuk menguji prasyarat, bentrok jadwal, kelas penuh, dan kelas batal. Jalankan, misalnya, `python main.py --validate-scenario schedule-conflict`.

## Menjalankan skenario tugas besar

| Skenario | Profil dan perintah awal | Yang diuji |
|---|---|---|
| 1. Perencanaan reguler 21 SKS | `python main.py --student-id M003 --academic-year 2026/2027 --term ganjil` lalu `/plan` | Riwayat terdahulu lulus dan beban 21 SKS |
| 2. Mata kuliah belum lulus | `python main.py --student-id M002` lalu `/courses` atau `/plan` | Retake IF103/IF201/IF202 dan prasyarat |
| 3. Target kelulusan | `python main.py --student-id M004` lalu `/graduation` | Target semester 8 dan batas estimasi dari aturan/katalog parsial |
| 4. Preferensi jadwal | `python main.py --student-id M005 --academic-year 2026/2027 --term ganjil` lalu `/plan` | IF202 memiliki alternatif kelas di luar waktu yang diblokir |
| 5. Kelas menjadi penuh | Buat rencana M003, aktifkan ANN003, lalu `/refresh` | IF201-G-A dikeluarkan dan kelas alternatif dipilih |
| 6. Preferensi konflik | `python main.py --student-id M006 --academic-year 2026/2027 --term ganjil` lalu `/plan` | Maksimal dua hari vs mata kuliah yang diminta; alternatif fleksibel menyebut trade-off |
| 7. Konsekuensi penundaan | `python main.py --student-id M001` lalu `/what-if IF103 ditunda` | IF104 bergantung pada IF103; risiko waktu lulus tetap dinyatakan sebagai estimasi |
| Career Advisor | `python main.py --student-id M001` lalu `/career` | Keterampilan yang disarankan dibandingkan dengan kompetensi yang tercatat |
| Academic Recovery Planner | `python main.py --student-id M002` lalu `/recovery` | Prioritas pemulihan untuk beberapa mata kuliah belum lulus |

Perintah `/refresh` membaca ulang pengumuman dan penawaran saat dijalankan. Untuk uji S5, lakukan perubahan ANN003 hanya pada data demo lokal, kemudian kembalikan status awalnya.

## Batasan data demo yang perlu diperhatikan
- `academic_records.json` berisi riwayat parsial/skenario untuk M001-M006. Kredit transfer serta ringkasan IPK/IPS bersifat sintetis dan tidak dihitung ulang dari seluruh mata kuliah yang ditampilkan.
- `curriculum.json` hanya memuat sebagian mata kuliah. Perhitungan persyaratan lulus secara lengkap tidak mungkin dari dataset parsial ini. Tool harus mengembalikan keterangan bahwa data belum lengkap.
- `prerequisites` berupa daftar kelompok `{"any_of": [...]}`. Seluruh kelompok wajib terpenuhi (AND antar kelompok; OR dalam kelompok). Untuk MK tanpa prasyarat gunakan `[]`.
- File JSON sumber data berbeda dengan hasil agen dalam `mocks/`. Jangan mengharapkan struktur `academic_records.json` identik dengan `ProfileOutput`, karena output agen adalah hasil pengolahan data.
- `preferred_days` adalah preferensi, sedangkan `unavailable_times` menjadi larangan jika `strict_schedule=true`.
- `requested_courses` memberi prioritas pada mata kuliah yang diminta; `max_class_days_per_week` menjadi batas hari keras. Rencana fleksibel dapat melonggarkan batas hari dan harus menampilkan trade-off.

Mata kuliah IF104 dan IF204–IF212 adalah entri khusus untuk skenario demo, bukan kode mata kuliah UNPAR. Aturan akademik di `academic_rules.json` tetap `is_official: false`; validasi demo dapat memunculkan `data_missing` selain pelanggaran skenario yang dimaksud.

## Pembagian
Anggota 1 menyiapkan dan memelihara enam sumber utama (`students`, `academic_records`, `curriculum`, `academic_rules`, `course_offerings`, `class_schedules`) serta pengumuman. Anggota 3 menangani `student_preferences` dan `career_mapping`. Anggota 2 memanfaatkan file ini untuk Planning/Validation.

## Cek file di macOS
Jalankan dari folder proyek:

```bash
python3 -m json.tool data/students.json > /dev/null
python3 -c 'import json,pathlib; p=list(pathlib.Path("data").glob("*.json")); [json.loads(x.read_text(encoding="utf-8")) for x in p]; print(f"{len(p)} file JSON valid")'
```
