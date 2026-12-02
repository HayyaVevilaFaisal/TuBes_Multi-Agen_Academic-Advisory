# Stubs — Kelompok 9

Fungsi sementara untuk menguji integrasi agen **tanpa** Ollama/LLM atau tools akademik asli. Sesuai kontrak `schemas.py` dan folder `mocks/` yang sudah disepakati.

## Penempatan

```
academic-advisory-system/
├── schemas.py
├── mocks/
│   ├── profile_result.json
│   ├── course_result.json
│   ├── planning_result.json
│   ├── validation_result.json
│   ├── validation_invalid_result.json
│   └── advisor_result.json
└── stubs/
    ├── __init__.py
    ├── agent_stubs.py
    ├── test_stubs.py
    └── README.md
```

Unduh dan ekstrak folder `stubs/` di root yang sama dengan `schemas.py` dan `mocks/`. Folder `mocks/` **tidak diduplikasi** di ZIP ini.

## Pemakaian

```python
from stubs.agent_stubs import analyze_profile

result = analyze_profile({
    "student_id": "M001",
    "target_academic_year": "2026/2027",
    "target_term": "genap",
})
print(result["data"]["max_sks"])
```

Fungsi yang tersedia:
- `analyze_profile(payload: ProfileInput)`
- `analyze_courses(payload: CourseInput)`
- `generate_study_plan(payload: PlanningInput)`
- `validate_study_plan(payload: ValidationInput, *, simulate_invalid=False)`
- `provide_advice(payload: AdvisorInput)`

`simulate_invalid=True` adalah pengaturan **khusus pengujian stub** untuk memakai `validation_invalid_result.json`. Bukan fungsi validasi asli, bukan keputusan dari data input.

Semua stub membaca fixture tetap dari JSON. Meskipun menerima `payload`, stub **tidak** menganalisis isi payload, selain memeriksa identitas contoh M001 dan beberapa kecocokan minimum. Stub tidak menghitung SKS, mengecek prasyarat, ataupun menguji bentrok jadwal. Gunakan hanya selama pengembangan; gantikan dengan implementasi agen sesungguhnya.

## Jalankan uji sederhana (MacBook / Windows)

Dari root proyek (yang berisi `schemas.py`):

```bash
python -m stubs.test_stubs
```

Hasil yang diharapkan: `BERHASIL: 5 stub agen dan 2 kondisi validasi dapat dipanggil.`

Jika `ModuleNotFoundError: schemas`, pastikan menjalankan dari root proyek. Jika `FileNotFoundError`, periksa lokasi folder `mocks/`.

## Pembagian

- Anggota 1 mengganti Profile dan Course Analysis dengan agen asli.
- Anggota 2 mengganti Planning dan Validation dengan agen asli.
- Anggota 3 menggunakan stub untuk Orchestrator sementara menunggu integrasi, dan mengganti Advisor dengan agen asli.

`handle_message()` Orchestrator tidak dibuat sebagai stub karena peran Orchestrator adalah mengoordinasikan fungsi-fungsi ini. Ia dapat dikembangkan langsung memakai stub lima agen.
