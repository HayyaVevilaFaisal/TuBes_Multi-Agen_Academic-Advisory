# Data simulasi Kelompok 9

Folder `data/` berisi **9 file JSON sumber data** untuk enam agen pada rancangan awal. Nama kunci utama (`student_id`, `course_code`, `class_id`, `curriculum_id`) selaras dengan `schemas.py` dan mock M001. Semua isi adalah simulasi, bukan data/peraturan resmi UNPAR.

## Kesesuaian dengan mocks
- `M001`: semester 5, IPK 3.4, IPS 3.3, SKS lulus 60, `max_sks=21`.
- `IF101` dan `IF102` lulus, `IF103` tidak lulus; `IF201` memenuhi prasyarat IF101, `IF202` tanpa prasyarat, `IF301` belum memenuhi prasyarat IF201.
- `IF201-A` 5 kursi tersedia (40-35), Senin 08:00-09:40; `IF202-A` 10 kursi (30-20), Selasa 10:00-11:40. Keduanya sesuai `PLAN001` 6 SKS.
- ANN001 merupakan **skenario belum diterapkan**, sehingga validasi default `PLAN001` sukses. Untuk simulasi validasi gagal, aktifkan pembatalan secara eksplisit dan ubah `course_offerings.json` status kelas menjadi `cancelled`, lalu hitung ulang analisis. Jangan menganggap dua kondisi validasi berlaku sekaligus.

## Batasan data demo yang perlu diperhatikan
- `academic_records.json` hanya mencantumkan dua mata kuliah lulus (masing-masing 3 SKS) dan satu gagal. Sisa **54 SKS** digambarkan sebagai transfer kredit simulasi; tidak digunakan untuk menyimpulkan kelulusan kode MK tertentu. GPA/IPS adalah ringkasan sintetis terpisah, tidak dihitung ulang dari tiga contoh nilai.
- `curriculum.json` hanya memuat sebagian mata kuliah. Perhitungan persyaratan lulus secara lengkap tidak mungkin dari dataset parsial ini. Tool harus mengembalikan keterangan bahwa data belum lengkap.
- `prerequisites` berupa daftar kelompok `{"any_of": [...]}`. Seluruh kelompok wajib terpenuhi (AND antar kelompok; OR dalam kelompok). Untuk MK tanpa prasyarat gunakan `[]`.
- File JSON sumber data berbeda dengan hasil agen dalam `mocks/`. Jangan mengharapkan struktur `academic_records.json` identik dengan `ProfileOutput`, karena output agen adalah hasil pengolahan data.
- `preferred_days` adalah preferensi, sedangkan `unavailable_times` menjadi larangan jika `strict_schedule=true`.

## Pembagian
Anggota 1 menyiapkan dan memelihara enam sumber utama (`students`, `academic_records`, `curriculum`, `academic_rules`, `course_offerings`, `class_schedules`) serta pengumuman. Anggota 3 menangani `student_preferences` dan `career_mapping`. Anggota 2 memanfaatkan file ini untuk Planning/Validation.

## Cek file di macOS
Jalankan dari folder proyek:

```bash
python3 -m json.tool data/students.json > /dev/null
python3 -c 'import json,pathlib; p=list(pathlib.Path("data").glob("*.json")); [json.loads(x.read_text(encoding="utf-8")) for x in p]; print(f"{len(p)} file JSON valid")'
```
