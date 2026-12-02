# Mock output agen — Kelompok 9

Folder ini berisi contoh **respons lengkap** agen (status, agent, data, message, sources) sesuai `schemas.py` dari paket kontrak Kelompok 9. Ini **bukan** data akademik resmi atau keluaran agen yang telah dieksekusi.

| Berkas | Tipe kontrak | Kegunaan |
| --- | --- | --- |
| `profile_result.json` | `ProfileOutput` | Profil mahasiswa M001 |
| `course_result.json` | `CourseOutput` | MK dan kelas yang memenuhi syarat |
| `planning_result.json` | `PlanningOutput` | Rencana PLAN001 (6 SKS) |
| `validation_result.json` | `ValidationOutput` | Validasi PLAN001 dalam kondisi kelas masih tersedia |
| `validation_invalid_result.json` | `ValidationOutput` | Contoh validasi gagal setelah pengumuman pembatalan IF201-A |
| `advisor_result.json` | `AdvisorOutput` | Analisis what-if menunda IF201 |

## Keselarasan contoh

- `student_id`: `M001`; `curriculum_id`: `K2024`.
- `IF101` sudah lulus, sehingga `IF201` memenuhi prasyarat dalam snapshot contoh.
- `IF201-A` dan `IF202-A` membentuk `PLAN001` dengan total 6 SKS.
- `validation_result.json` adalah snapshot **sebelum** pengumuman pembatalan kelas diterapkan.
- `validation_invalid_result.json` merupakan skenario alternatif **setelah** pengumuman `ANN001` yang membatalkan `IF201-A`; jangan gabungkan kedua status validasi sebagai kondisi yang berlaku bersamaan.
- `advisor_result.json` membahas risiko menunda `IF201` karena berpengaruh pada `IF301`.

## Cara menggunakan

Letakkan direktori `mocks/` di root repository yang sama dengan `schemas.py`. Python dapat membacanya melalui `json.load(...)`; untuk Planning, ambil bagian `profile_result["data"]` dan `course_result["data"]`, **bukan** seluruh objek responsnya, jika fungsi mengikuti `PlanningInput`.

Contoh singkat:

```python
import json
from pathlib import Path

root = Path(__file__).resolve().parent
with (root / "mocks" / "profile_result.json").open(encoding="utf-8") as f:
    profile_result = json.load(f)
profile_data = profile_result["data"]
```

File stub (`agent_stubs.py`) bisa dibuat kemudian jika dibutuhkan; mock ini sengaja hanya memuat data.
