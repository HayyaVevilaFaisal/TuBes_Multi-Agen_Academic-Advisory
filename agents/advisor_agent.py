# impor modul untuk membaca JSON, menentukan lokasi file, dan mendukung tipe data fleksibel.
import json
from pathlib import Path
from typing import Any

# memakai kontrak input-output Advisor Agent yang disepakati dalam schemas.py.
from schemas import AdvisorInput, AdvisorOutput

# menetukan lokasi utama proyek agar data dapat ditemukan dari folder agents/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# menetapkan aturan bagi LLM agar rekomendasi berdasarkan data dan keluarannya berupa JSON terstruktur.
SYSTEM_PROMPT = """\
Anda adalah Advisor Agent untuk sistem konsultasi akademik.
Gunakan hanya fakta dalam konteks yang diberikan. Jangan mengarang aturan,
penawaran, prasyarat, atau ketersediaan kelas. Bedakan fakta dan asumsi.
Untuk rekomendasi karier, gunakan hanya career_paths yang tersedia. Mata kuliah
yang direkomendasikan dari career_paths bukan berarti otomatis eligible atau
ditawarkan semester ini.
Untuk analisis what-if, gunakan course_analysis, what_if_plan, dan
what_if_validation sebagai sumber fakta. Jangan mengarang prasyarat atau
ketersediaan pada semester mendatang. Jika data tidak menyebutkannya, katakan
bahwa informasi tersebut belum tersedia. Jangan menyebut rencana what-if valid
jika what_if_validation.is_valid bernilai false.
Untuk analisis karier, career_paths hanya berisi rekomendasi jalur dan mata
kuliah. Jangan menyatakan mata kuliah rekomendasi memenuhi SKS wajib/pilihan,
kelayakan, atau syarat kelulusan kecuali graduation_credit_validation secara
eksplisit berstatus verified dan rules_official bernilai true. Jika validasi
tidak tersedia, berstatus unknown/incomplete, atau aturan tidak resmi, nyatakan
bahwa pemenuhan SKS belum dapat dipastikan.
Kembalikan hanya satu objek JSON dengan field:
analysis_type, recommendation, reasons, risks, suggested_course_codes,
next_steps, assumptions. analysis_type harus sama dengan input. reasons,
risks, suggested_course_codes, next_steps, dan assumptions harus berupa array.
recommendation harus berupa satu string biasa, bukan objek atau array.
Jangan gunakan markdown code fence. Ikuti bentuk JSON ini:
{
  "analysis_type": "what_if",
  "recommendation": "Satu kalimat rekomendasi.",
  "reasons": ["Alasan berdasarkan konteks."],
  "risks": [],
  "suggested_course_codes": [],
  "next_steps": ["Langkah berikutnya."],
  "assumptions": []
}
"""

# ambil teks keluaran dari Strands Agent, baik berupa string maupun objek respons.
def _result_text(result: Any) -> str:
    if isinstance(result, str):
        return result

    message = getattr(result, "message", None)
    if isinstance(message, dict):
        content = message.get("content", [])
        if isinstance(content, list):
            texts = [
                item["text"]
                for item in content
                if isinstance(item, dict) and isinstance(item.get("text"), str)
            ]
            if texts:
                return "\n".join(texts)

    return str(result)


# ubah keluaran LLM menjadi JSON dan memvalidasi kelengkapan serta tipe datanya.
def _parse_advice(raw: str, expected_type: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[:-3].strip()

    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("Advisor Agent harus mengembalikan objek JSON.")

    required = {
        "analysis_type",
        "recommendation",
        "reasons",
        "risks",
        "suggested_course_codes",
        "next_steps",
        "assumptions",
    }
    missing = required.difference(parsed)
    if missing:
        raise ValueError(
            "Respons Advisor Agent tidak lengkap: " + ", ".join(sorted(missing))
        )
    if parsed["analysis_type"] != expected_type:
        raise ValueError("analysis_type dari Advisor Agent tidak sesuai input.")
    if not isinstance(parsed["recommendation"], str):
        raise ValueError(
            "recommendation harus berupa string; model mengembalikan "
            f"{type(parsed['recommendation']).__name__}."
        )
    for field in required - {"analysis_type", "recommendation"}:
        if not isinstance(parsed[field], list) or not all(
            isinstance(item, str) for item in parsed[field]
        ):
            raise ValueError(f"{field} harus berupa daftar string.")

    return parsed


# menyusun konteks akademik, menjalankan LLM, memeriksa hasil, dan mengembalikan rekomendasi.
def provide_advice(payload: AdvisorInput) -> AdvisorOutput:
    """Generate evidence-grounded advice using the configured Strands model."""
    # menyiapkan data permintaan dan konteks mahasiswa untuk dikirim ke model.
    data: dict[str, Any] = {
        "question": payload["question"],
        "analysis_type": payload["analysis_type"],
        "profile": payload["profile"],
        "preferences": payload["preferences"],
        "validated_plans": payload["validated_plans"],
        "graduation_plan": payload["graduation_plan"],
        "what_if_change": payload["what_if_change"],
        "course_analysis": payload.get("course_analysis"),
        "what_if_plan": payload.get("what_if_plan"),
        "what_if_validation": payload.get("what_if_validation"),
        "graduation_credit_validation": payload.get(
            "graduation_credit_validation"
        ),
    }
    sources = ["student_preferences.json"]

    # membaca pemetaan karier dari JSON hanya ketika diminta analisis karier.
    if payload["analysis_type"] == "career":
        career_path = PROJECT_ROOT / "data" / "career_mapping.json"
        with career_path.open("r", encoding="utf-8") as file:
            career_data = json.load(file)
        if not isinstance(career_data, dict) or not isinstance(
            career_data.get("career_paths"), list
        ):
            raise ValueError("Format data/career_mapping.json tidak valid.")
        data["career_paths"] = career_data["career_paths"]
        sources.append("career_mapping.json")

    # impor strands dan model ketika diperlukan, lalu meminta rekomendasi dari LLM.
    # Import lazily so schema, routing, and mock-backed tests do not require a
    # running Ollama service or initialize the model.
    from strands import Agent

    from config import get_model

    agent = Agent(model=get_model(), system_prompt=SYSTEM_PROMPT)
    result = agent(json.dumps(data, ensure_ascii=False))
    advice = _parse_advice(_result_text(result), payload["analysis_type"])

    # mengembalikan hasil sesuai kontrak AdvisorOutput beserta sumber datanya.
    return {
        "status": "success",
        "agent": "advisor_agent",
        "data": advice,
        "message": None,
        "sources": sources,
    }
