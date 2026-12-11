# LLM-Based Academic Advisory and Study Planning System

**Tugas Besar Sistem Multi Agen — Kelompok 9**
Program Studi Informatika, Universitas Katolik Parahyangan
Semester Ganjil 2026/2027

Sistem multi-agen berbasis Large Language Model (LLM) untuk membantu mahasiswa menganalisis kondisi akademik, memilih mata kuliah, menyusun rencana studi semester dan hingga lulus, serta mengevaluasi keputusan akademik. Sistem dikembangkan menggunakan **Python 3.12.x**, **Strands Agents SDK**, dan **Ollama** dengan model standar **`qwen2.5:3b`**.

> **Status proyek:** kerangka awal, kontrak antaragen, dataset simulasi, mock, dan stub disiapkan untuk pengembangan paralel. Stub/mock bukan implementasi akhir. Rekomendasi sistem hanya alat bantu, bukan keputusan akademik resmi.

## 1. Anggota dan pembagian implementasi

| Bidang kerja / branch | Agen | Fokus implementasi |
|---|---|---|
| **Academic Data & Analysis** — `feature/profile-course` | Profile Agent, Course Analysis Agent | Membaca LHS dan aturan akademik; menganalisis SKS, nilai, prasyarat, mata kuliah, jadwal, kuota, dan prioritas pengambilan. |
| **Study Planning & Validation** — `feature/planning-validation` | Planning Agent, Validation Agent | Menyusun beberapa alternatif rencana studi dan rencana hingga lulus; memeriksa prasyarat, batas SKS, bentrok jadwal, serta kuota; merevisi rencana yang gagal validasi. |
| **Orchestration & Academic Advisory** — `feature/orchestrator-advisor` | Orchestrator Agent, Advisor Agent | CLI, pemilihan agen, koordinasi, memory/context, log aktivitas, analisis *what-if*, rekomendasi peminatan dan karier, serta *academic recovery*. |

**Catatan kesesuaian sumber:** pada bagian awal PDF *Env Setup_TuBes SMA*, baris “Academic Data & Analysis” masih memuat daftar agen dan tugas Planning/Validation yang sama dengan bagian kedua. Tabel di atas mengikuti pembagian **Profile & Course Analysis / Planning & Validation / Orchestrator & Advisor** yang dijelaskan pada bagian pembagian tanggung jawab data dalam PDF serta rancangan awal Kelompok 9. Pembagian ini perlu disetujui bersama sebelum implementasi.

## 2. Teknologi dan persyaratan

| Komponen | Standar kelompok |
|---|---|
| Python | **3.12.x** di virtual environment `.venv` |
| Framework agen | Strands Agents SDK (`strands-agents[ollama]`) |
| Runtime LLM | Ollama, berjalan lokal |
| Model standar | **`qwen2.5:3b`** |
| Data akademik | JSON lokal, data sintetis/anonim |
| Antarmuka awal | Command Line Interface (CLI) |
| Kolaborasi | Git dan GitHub, dengan branch fitur per anggota |

Versi Python utama perangkat boleh berbeda. Yang penting, `.venv` proyek dibuat menggunakan Python 3.12.x. Dependensi yang dipakai bersama mengikuti `requirements.txt` di repository.

**Repository:** [TuBes_Multi-Agen_Academic-Advisory](https://github.com/HayyaVevilaFaisal/TuBes_Multi-Agen_Academic-Advisory)

## 3. Struktur proyek

```text
TuBes_Multi-Agen_Academic-Advisory/
├── agents/                  # Implementasi enam agen
├── tools/                   # Fungsi Python pembaca data, komputasi, validasi
├── data/                    # Sumber data akademik (JSON)
│   ├── students.json
│   ├── academic_records.json
│   ├── curriculum.json
│   ├── academic_rules.json
│   ├── course_offerings.json
│   ├── class_schedules.json
│   ├── academic_announcements.json
│   ├── student_preferences.json
│   └── career_mapping.json
├── mocks/                   # Contoh output agen
│   ├── profile_result.json
│   ├── course_result.json
│   ├── planning_result.json
│   ├── validation_result.json
│   ├── validation_invalid_result.json
│   └── advisor_result.json
├── stubs/                   # Fungsi sementara pemuat mock
│   ├── __init__.py
│   ├── agent_stubs.py
│   └── test_stubs.py
├── memory/                  # Data sesi dan rencana studi saat runtime
├── logs/                    # Log aktivitas agen/tools saat runtime
├── tests/                   # Pengujian unit dan integrasi
├── schemas.py              # Kontrak input/output antaragen
├── config.py               # Konfigurasi model Ollama
├── main.py                 # Entry point CLI (jika telah diimplementasikan)
├── requirements.txt
├── .gitignore
└── README.md
```

> Struktur ini merupakan susunan target. Sebagian file/folder bisa belum terisi jika modulnya masih dalam pengembangan. Jangan mengunggah `.venv/`, model Ollama, data pribadi, maupun riwayat konsultasi asli.

## 4. Memulai proyek dari GitHub

### 4.1 Prasyarat perangkat

1. Instal **Git** dan **Python 3.12.x**.
2. Instal **Ollama** dari [ollama.com/download](https://ollama.com/download).
3. Instal editor, misalnya **Visual Studio Code**.
4. Pastikan koneksi internet tersedia saat mengunduh dependensi dan model. Setelah terunduh, model dapat berjalan lokal.

Periksa instalasi:

```bash
git --version
ollama --version
ollama list
```

### 4.2 Clone repository

Gunakan URL SSH jika akun GitHub sudah terhubung dengan SSH key:

```bash
git clone git@github.com:HayyaVevilaFaisal/TuBes_Multi-Agen_Academic-Advisory.git
cd TuBes_Multi-Agen_Academic-Advisory
```

Alternatif melalui HTTPS:

```bash
git clone https://github.com/HayyaVevilaFaisal/TuBes_Multi-Agen_Academic-Advisory.git
cd TuBes_Multi-Agen_Academic-Advisory
```

Untuk repository privat, pastikan pemilik repository sudah mengundang akun GitHub anggota dan undangannya diterima.

### 4.3 Membuat virtual environment — macOS

Cek versi:

```bash
python3.12 --version
```

Buat dan aktifkan `.venv` **dari root proyek**:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python --version
```

Jika `python3.12` tidak dikenali tetapi instalasi Python 3.12 dari python.org tersedia, gunakan path berikut untuk membuat environment:

```bash
/Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -m venv .venv
source .venv/bin/activate
```

Output `python --version` harus menunjukkan `Python 3.12.x`. Tanda `(.venv)` biasanya terlihat pada prompt Terminal.

### 4.4 Membuat virtual environment — Windows PowerShell

```powershell
py -3.12 --version
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python --version
```

Jika PowerShell membatasi eksekusi skrip, gunakan Command Prompt (`.venv\Scripts\activate.bat`) atau sesuaikan kebijakan eksekusi untuk sesi saat ini sesuai aturan perangkat.

### 4.5 Instal dependensi

Dengan `.venv` aktif, jalankan pada macOS **atau** Windows:

```bash
python -m pip install -r requirements.txt
```

Periksa paket utama:

```bash
python -c "import strands; from strands.models.ollama import OllamaModel; print('Strands + Ollama provider tersedia')"
```

**Jangan** menimpa `requirements.txt` bersama menggunakan hasil `pip freeze` dari setiap laptop. Perubahan dependensi perlu disepakati, diuji, lalu dikomit melalui branch fitur.

### 4.6 Instal dan uji model Ollama

Unduh model standar kelompok **pada setiap laptop**:

```bash
ollama pull qwen2.5:3b
ollama list
```

Jalankan tes interaktif:

```bash
ollama run qwen2.5:3b
```

Ketik pertanyaan sederhana, misalnya `Jelaskan AI agent dalam satu kalimat.`. Ketik `/bye` untuk keluar. Jika aplikasi Ollama belum berjalan, jalankan aplikasinya; pada instalasi tanpa layanan aktif dapat digunakan `ollama serve` di terminal terpisah. Jangan menjalankan dua server pada port yang sama.

Model disimpan oleh Ollama secara lokal dan **tidak** masuk ke repository GitHub.

### 4.7 Pengaturan model untuk aplikasi

Seluruh agen harus mengambil konfigurasi model dari `config.py`, bukan menulis model berbeda di tiap file agen. Contoh konfigurasi yang disepakati:

```python
import os
from strands.models.ollama import OllamaModel

MODEL_ID = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")


def get_model():
    return OllamaModel(
        host=OLLAMA_HOST,
        model_id=MODEL_ID,
        temperature=0.1,
        max_tokens=2048,
    )
```

Jika `config.py` di repository sudah berisi konfigurasi tersebut, **tidak perlu menyalinnya lagi**.

Untuk menetapkan model pada terminal yang sedang digunakan:

**macOS (zsh):**

```bash
export OLLAMA_MODEL="qwen2.5:3b"
```

**Windows (PowerShell):**

```powershell
$env:OLLAMA_MODEL = "qwen2.5:3b"
```

Pengaturan di atas hanya berlaku untuk sesi terminal tersebut. Nilai default `config.py` tetap `qwen2.5:3b`, sehingga pengaturan manual tidak wajib bila tidak ada override lain.

### 4.8 Pemeriksaan awal

```bash
python --version
ollama list
python -c "from config import get_model; print(get_model())"
```

Untuk menguji respons aktual melalui Strands (perintah ini dapat menggunakan komputasi lokal):

```bash
python -c "from strands import Agent; from config import get_model; print(Agent(model=get_model())('Jawab satu kata: Halo'))"
```

Jika tersedia berkas pengujian stub dalam repository:

```bash
python -m stubs.test_stubs
```

Bila `main.py` sudah diimplementasikan dan disepakati sebagai entry point:

```bash
python main.py
```

Tidak semua modul sudah tentu siap pada tahap awal. Kegagalan karena agen yang belum diimplementasikan perlu dibedakan dari kegagalan environment.

### 4.9 Mengakhiri virtual environment

```bash
deactivate
```

Ini opsional dan tidak diperlukan sebelum menjalankan perintah Git.

## 5. Sumber data JSON

Sembilan file data merupakan **sumber informasi akademik**, bukan output agen. Tools Python membaca data dari folder `data/` dan memberikan hasil pemrosesan kepada agen.

| File | Fungsi |
|---|---|
| `students.json` | Profil, ID, program studi, angkatan, semester, kurikulum, status mahasiswa. |
| `academic_records.json` | LHS, IPS/IPK, nilai, dan riwayat SKS. |
| `curriculum.json` | Mata kuliah wajib/pilihan, SKS, semester rekomendasi, prasyarat. |
| `academic_rules.json` | Batas SKS, ketentuan nilai, kelulusan, dan pengulangan MK. |
| `course_offerings.json` | Penawaran mata kuliah, kelas, dosen, kapasitas, jumlah peserta. |
| `class_schedules.json` | Jadwal kuliah/praktikum, waktu, hari, ruangan. |
| `academic_announcements.json` | Pembatalan kelas, perubahan jadwal dan kuota. |
| `student_preferences.json` | Target SKS, target lulus, minat, karier, preferensi jadwal. |
| `career_mapping.json` | Hubungan peminatan, mata kuliah, keterampilan, dan karier. |

**Aturan konsistensi:**

- Gunakan nama atribut bahasa Inggris berformat `snake_case`.
- Hubungkan data mahasiswa dengan `student_id`, kurikulum dengan `curriculum_id`, mata kuliah dengan `course_code`, dan kelas dengan `class_id`.
- Seluruh kode dan ID yang merujuk entitas sama harus konsisten antarfile.
- Gunakan data anonim/sintetis. Dataset awal masih parsial dan boleh diperluas untuk pengujian.
- Setiap perubahan struktur data harus dikoordinasikan karena dapat berdampak pada `schemas.py` dan tools anggota lain.

**Tanggung jawab pengelolaan data:**

- **Academic Data & Analysis:** `students.json`, `academic_records.json`, `curriculum.json`, `academic_rules.json`, `course_offerings.json`, `class_schedules.json`, `academic_announcements.json`.
- **Study Planning & Validation:** menggunakan data sumber dan menghasilkan rencana studi serta hasil validasi; tidak mengubah format data sumber secara sepihak.
- **Orchestration & Advisor:** `student_preferences.json`, `career_mapping.json`, riwayat konsultasi, dan konteks mahasiswa.

## 6. Kontrak antaragen (`schemas.py`)

Sebelum implementasi, seluruh anggota harus mengikuti input-output yang didefinisikan dalam `schemas.py`. Kontrak menentukan fungsi, parameter, struktur respons, dan status agar agen dapat dikembangkan secara paralel.

| Agen | Fungsi utama yang disepakati | Hasil utama |
|---|---|---|
| Profile | `analyze_profile()` | Profil akademik, batas SKS, MK lulus/gagal. |
| Course Analysis | `analyze_courses()` | MK eligible/ineligible, prioritas, kelas tersedia. |
| Planning | `generate_study_plan()` | Alternatif rencana studi dan rencana hingga lulus. |
| Validation | `validate_study_plan()` | Status validasi dan daftar pelanggaran. |
| Advisor | `provide_advice()` | Analisis *what-if*, risiko, saran akademik/karier/pemulihan. |
| Orchestrator | `handle_message()` | Respons akhir, agen yang digunakan, hasil koordinasi. |

Format respons standar mengikuti `schemas.py`, dengan status:

- `success` — berhasil memproses permintaan.
- `needs_clarification` — perlu informasi tambahan dari mahasiswa.
- `error` — proses gagal atau data yang dibutuhkan tidak tersedia.

Format respons harus tetap sesuai kontrak; jangan menambah/mengubah atribut wajib secara sepihak. Contoh data pada `mocks/` dapat dijadikan acuan selama pengembangan.

## 7. Alur komunikasi dan orkestrasi

Sistem menggunakan **Centralized Orchestration**:

1. Orchestrator menerima permintaan mahasiswa, membaca konteks, dan menentukan agen yang relevan.
2. Agen selain Orchestrator **tidak** memanggil agen lain secara langsung.
3. Hasil setiap agen dikembalikan ke Orchestrator sesuai `schemas.py`.
4. Orchestrator meneruskan hasil yang diperlukan kepada agen lain, lalu menggabungkan respons akhir.
5. Permintaan sederhana tidak perlu menjalankan keenam agen.

### 7.1 Routing berdasarkan permintaan

| Permintaan mahasiswa | Alur agen |
|---|---|
| Analisis kondisi akademik | Profile |
| MK yang dapat diambil | Profile → Course Analysis |
| Rencana studi semester | Profile → Course Analysis → Planning → Validation |
| Rencana studi hingga lulus | Profile → Course Analysis → Planning → Validation → Advisor |
| Analisis *what-if* | Profile → Course Analysis/Planning sesuai kebutuhan → Advisor |
| Rekomendasi peminatan dan karier | Profile → Advisor |
| Academic Recovery Planner | Profile → Course Analysis → Advisor; lanjut Planning/Validation jika dibutuhkan |
| Perubahan jadwal/kuota | Course Analysis → Planning → Validation, menggunakan konteks profil/rencana yang ada |

### 7.2 Validasi dan revisi rencana

1. Planning menghasilkan alternatif rencana.
2. Orchestrator meminta Validation memeriksa prasyarat, batas SKS, bentrok jadwal, penawaran, dan kuota.
3. Jika valid, rencana bisa disampaikan sebagai alternatif yang memenuhi batasan.
4. Jika tidak valid, Validation mengembalikan `violations`; Orchestrator meneruskannya ke Planning untuk revisi.
5. Batasi revisi **maksimal tiga kali**. Jika tetap gagal, jelaskan penyebab dan alternatif yang mungkin, tanpa mengklaim rencana sudah valid.

### 7.3 Memory, context, dan log

- Orchestrator mempertahankan konteks percakapan untuk konsultasi multi-turn.
- Simpan preferensi, target kelulusan, rencana sebelumnya, dan riwayat berdasarkan `student_id` dan `session_id`.
- Berikan hanya konteks yang relevan kepada tiap agen.
- Jadwal, kuota, dan informasi akademik yang berubah harus dicek ulang pada sumber data terbaru.
- Catat ID sesi, agen, tools, status, ringkasan input/output, waktu, dan error. Hindari mencatat data sensitif yang tidak diperlukan.
- File sesi dan log runtime tidak diunggah ke repository.

## 8. Mock data dan stub function

`mocks/` dan `stubs/` memungkinkan semua anggota bekerja secara paralel sebelum implementasi agen lain selesai.

- **Mock data:** contoh output dalam JSON sesuai kontrak `schemas.py`.
- **Stub:** fungsi Python sementara yang memuat mock tanpa memanggil LLM atau tools nyata.

| Mock | Isi |
|---|---|
| `profile_result.json` | Contoh analisis profil. |
| `course_result.json` | Contoh analisis MK eligible/ineligible. |
| `planning_result.json` | Contoh rencana studi. |
| `validation_result.json` | Contoh validasi berhasil. |
| `validation_invalid_result.json` | Contoh validasi gagal untuk menguji revisi. |
| `advisor_result.json` | Contoh saran akademik. |

Untuk menguji stub (jika file sudah ada):

```bash
python -m stubs.test_stubs
```

Stub harus diganti dengan pemanggilan implementasi asli sebelum demonstrasi akhir. Jangan menyatakan hasil mock sebagai hasil analisis LLM atau hasil validasi nyata.

### 8.1 Implementasi Profile dan Course Analysis

Implementasi deterministik tersedia pada `agents/profile_agent.py` dan
`agents/course_analysis_agent.py`. Keduanya menggunakan kontrak di `schemas.py`
dan membaca JSON dari `data/`; pemanggilan tidak memerlukan Ollama.

- `analyze_profile(ProfileInput)` menghitung mata kuliah lulus/gagal dari aturan nilai,
  SKS maksimum dari IPS terakhir, serta persyaratan kurikulum yang masih diketahui.
- `analyze_courses(CourseInput)` menganalisis mata kuliah yang ditawarkan pada
  semester tujuan, prasyarat, jadwal, sisa kuota, dan pengumuman yang sudah
  diterapkan. Pengumuman skenario dengan `applied: false` tidak mengubah hasil.
- Karena data mahasiswa dan katalog saat ini parsial, respons menyertakan
  peringatan dan tidak mengklaim bahwa hasilnya merupakan keputusan akademik resmi.
- `stubs/agent_stubs.py` tetap menjadi stub berbasis mock untuk integrasi agen lain;
  gunakan modul `agents` untuk hasil analisis data sesungguhnya.

Jalankan pengujian implementasi dan stub dari root proyek:

```bash
python -m unittest discover -s tests -v
python -m stubs.test_stubs
```

## 9. Alur kerja Git untuk tiga anggota

Ketiga **branch fitur sudah disiapkan dari `main` dan di-push ke GitHub oleh koordinator**. Setiap anggota **tidak perlu membuat branch baru**; cukup clone repository, mengambil branch yang sudah tersedia, lalu mulai coding pada branch tersebut.

| Pembagian tugas | Branch yang digunakan |
|---|---|
| Profile Agent & Course Analysis Agent | `feature/profile-course` |
| Planning Agent & Validation Agent | `feature/planning-validation` |
| Orchestrator Agent & Advisor Agent | `feature/orchestrator-advisor` |
| Integrasi bersama | `main` (tidak dipakai untuk coding langsung) |

### 9.1 Persiapan pertama kali: clone dan pindah ke branch masing-masing

1. Terima undangan kolaborator repository GitHub terlebih dahulu.
2. Clone repository menggunakan **salah satu** cara berikut.

**SSH** (jika SSH key GitHub sudah dikonfigurasi):

```bash
git clone git@github.com:HayyaVevilaFaisal/TuBes_Multi-Agen_Academic-Advisory.git
cd TuBes_Multi-Agen_Academic-Advisory
```

**HTTPS** (alternatif SSH):

```bash
git clone https://github.com/HayyaVevilaFaisal/TuBes_Multi-Agen_Academic-Advisory.git
cd TuBes_Multi-Agen_Academic-Advisory
```

3. Ambil daftar branch dari GitHub dan periksa ketersediaannya:

```bash
git fetch origin
git branch -a
```

4. **Pilih hanya satu perintah** sesuai pembagian tugas:

```bash
# Anggota 1 — Profile & Course Analysis
git switch --track origin/feature/profile-course
```

```bash
# Anggota 2 — Planning & Validation
git switch --track origin/feature/planning-validation
```

```bash
# Anggota 3 — Orchestrator & Advisor
git switch --track origin/feature/orchestrator-advisor
```

`git switch --track` hanya digunakan pada pertama kali ketika branch lokal belum ada. Jika branch lokal sudah dibuat sebelumnya, gunakan `git switch feature/nama-branch` tanpa `--track`.

5. Verifikasi branch aktif dan status proyek:

```bash
git branch --show-current
git status
```

**Pastikan branch yang muncul adalah branch milik anggota, bukan `main`.** Setelah itu, lanjutkan setup Python/Ollama sesuai Bagian 4, lalu implementasikan agen dan tools masing-masing dengan mengikuti `schemas.py`.

### 9.2 Pekerjaan harian di branch masing-masing

Sebelum mulai mengedit pada hari berikutnya:

```bash
# Pastikan sudah berada di branch tugas sendiri
git branch --show-current

# Ambil perubahan terbaru pada branch tersebut
git pull --ff-only
```

Setelah menambah atau mengubah kode:

```bash
# Cek file yang berubah
git status

# Stage file pekerjaan yang memang ingin di-commit
git add agents/ tools/ tests/

# Periksa kembali file yang akan masuk commit
git diff --cached --stat

# Commit perubahan
git commit -m "Implement assigned agent module"

# Push ke branch yang sedang aktif
git push
```

Perintah `git add agents/ tools/ tests/` hanyalah contoh; sesuaikan dengan file yang benar-benar diubah (misalnya `memory/` atau `main.py`). Hindari `git add .` tanpa memeriksa file dahulu. `.venv/`, `.env`, log runtime, dan data pribadi tidak boleh ikut di-commit. `git push` tanpa nama branch akan bekerja bila tracking branch sudah disetel pada langkah pertama.

### 9.3 Mengambil perubahan terbaru dari `main`

Ketika ada pembaruan **bersama** pada `main` (misalnya revisi `schemas.py`, `data/`, atau `requirements.txt`), anggota perlu memasukkannya ke branch masing-masing. Lakukan hanya saat working tree bersih (perubahan sudah di-commit atau disimpan secara aman):

```bash
# Tetap berada pada branch fitur milik sendiri
git fetch origin
git merge origin/main
```

Jika ada konflik, selesaikan konflik pada file yang ditunjukkan oleh `git status`, lanjutkan merge sesuai petunjuk Git, lalu `git push`. Jangan menggunakan `git push --force` untuk menyelesaikan konflik. Sebelum mengubah kontrak bersama (`schemas.py`) atau format JSON, diskusikan dengan semua anggota.

### 9.4 Menggabungkan hasil ke `main` melalui Pull Request

1. Pastikan kode agen dan unit test pada branch masing-masing sudah berjalan.
2. Push commit terakhir dengan `git push`.
3. Di GitHub, buka **Pull requests → New pull request**.
4. Pilih **base: `main`** dan **compare: branch anggota**.
5. Beri judul dan deskripsi perubahan, termasuk agen, tools, file JSON, serta pengujian yang dilakukan.
6. Minta anggota lain mereview. Setelah disetujui dan konflik terselesaikan, lakukan merge ke `main`.

Jangan mengerjakan fitur langsung pada `main`. Pengujian end-to-end dilakukan setelah integrasi, dan stub/mock harus diganti dengan implementasi asli untuk demo akhir.

### 9.5 Kesalahan Git yang perlu dihindari

| Situasi | Tindakan |
|---|---|
| Baru clone dan branch sudah ada di GitHub | Gunakan `git fetch origin` lalu `git switch --track origin/feature/...`; **jangan** `git switch -c` untuk membuat branch fitur kedua. |
| Ingin kembali ke branch sendiri | Gunakan `git switch feature/nama-branch`. |
| `git push` ditolak karena perubahan baru di remote | Periksa status dan gunakan `git pull --ff-only` pada branch fitur yang sama; jika ada riwayat divergen, koordinasikan penyelesaiannya. |
| `git status` menunjukkan file luar proyek | Periksa `git rev-parse --show-toplevel` sebelum staging. |
| Perlu mengubah `schemas.py` atau data bersama | Diskusikan perubahan dan gabungkan melalui Pull Request agar seluruh anggota mengetahui kontrak terbaru. |

## 10. Pengujian dan ketentuan selesai

Sebelum integrasi, setiap anggota perlu memastikan:

1. JSON yang digunakan dapat dibaca Python, konsisten antarfile, dan menggunakan data simulasi.
2. Input/output agen mematuhi `schemas.py`.
3. Tools deterministik diuji secara terpisah dari LLM.
4. Agen dapat menerima mock input dan menghasilkan respons terstruktur.
5. Stub dapat diganti dengan implementasi asli tanpa mengubah kontrak.
6. Alur orkestrasi mencatat pemanggilan agen dan tools.
7. Validasi mendeteksi pelanggaran dan proses revisi memiliki batas yang jelas.
8. Pengujian integrasi mencakup rencana reguler, prasyarat tidak terpenuhi, jadwal bentrok, kelas penuh/batal, rencana hingga lulus, *what-if*, dan konsultasi lanjutan.

## 11. Troubleshooting singkat

| Gejala | Pemeriksaan |
|---|---|
| `python --version` bukan 3.12.x | Aktifkan `.venv` yang dibuat menggunakan Python 3.12. |
| `ModuleNotFoundError: strands` | Aktifkan `.venv`, lalu `python -m pip install -r requirements.txt`. |
| `model 'qwen2.5:3b' not found` | Jalankan `ollama list` dan `ollama pull qwen2.5:3b`. |
| `Connection refused` ke Ollama | Pastikan aplikasi/server Ollama berjalan pada `localhost:11434`. |
| Respons model terpotong / token limit | Periksa batas `max_tokens`, prompt, dan output; catat error sebelum mengubah konfigurasi bersama. |
| `python -m stubs.test_stubs` gagal | Pastikan folder `mocks/` dan `stubs/` berada di root proyek. |
| Git menampilkan file di luar proyek | Periksa `git rev-parse --show-toplevel` sebelum `git add .`. |

## 12. Catatan pengembangan

- Semua data mahasiswa harus sintetis atau anonim.
- Mekanisme ekstraksi otomatis dari PDF/Excel bukan keharusan selama informasi sumber dapat dibaca oleh tools yang dirancang.
- Rekomendasi harus mencantumkan sumber data dan menjelaskan informasi yang belum tersedia atau asumsi yang digunakan.
- Sistem tidak melakukan registrasi mata kuliah secara otomatis.
- Dokumentasikan arsitektur dan interaksi sesuai metodologi Prometheus untuk laporan tugas besar.

---

**Acuan:** Dokumen kelompok *Environment Setup Tugas Besar Sistem Multi Agen* dan rancangan awal *LLM-Based Academic Advisory and Study Planning System*. README ini menambahkan langkah instalasi, pengujian, dan workflow Git yang bersifat petunjuk teknis implementasi.