"""Stub sementara untuk integrasi Tugas Besar SMA Kelompok 9.

Mengembalikan fixture dari folder mocks/ yang sudah disepakati, tanpa LLM,
Tanpa membaca data akademik asli dan tanpa menjalankan tools asli.
Jangan gunakan sebagai implementasi final atau sumber rekomendasi nyata.
"""

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from schemas import (
    AdvisorInput, AdvisorOutput, CourseInput, CourseOutput,
    PlanningInput, PlanningOutput, ProfileInput, ProfileOutput,
    ValidationInput, ValidationOutput,
)

# Lokasi: <root proyek>/stubs/agent_stubs.py dan <root proyek>/mocks/*.json
PROJECT_ROOT = Path(__file__).resolve().parent.parent
MOCK_DIR = PROJECT_ROOT / "mocks"


def load_mock(filename: str) -> dict[str, Any]:
    """Muat fixture JSON. Deepcopy mencegah perubahan antar-pemanggilan."""
    path = MOCK_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(
            f"Mock tidak ditemukan: {path}. Salin folder mocks/ sejajar stubs/."
        )
    with path.open("r", encoding="utf-8") as file:
        result = json.load(file)
    if not isinstance(result, dict):
        raise ValueError(f"Isi mock harus berupa objek JSON: {filename}")
    return deepcopy(result)


def _check_student(student_id: str) -> None:
    if student_id != "M001":
        raise ValueError(
            "Stub ini hanya memiliki data simulasi M001; "
            "gunakan implementasi agen asli untuk mahasiswa lain."
        )


def analyze_profile(payload: ProfileInput) -> ProfileOutput:
    """Stub Profile Agent: hanya fixture untuk M001."""
    _check_student(payload["student_id"])
    return load_mock("profile_result.json")  # type: ignore[return-value]


def analyze_courses(payload: CourseInput) -> CourseOutput:
    """Stub Course Analysis Agent: menerima ProfileData sesuai schemas.py."""
    _check_student(payload["profile"]["student_id"])
    return load_mock("course_result.json")  # type: ignore[return-value]


def generate_study_plan(payload: PlanningInput) -> PlanningOutput:
    """Stub Planning Agent: mengembalikan alternatif PLAN001 contoh."""
    _check_student(payload["profile"]["student_id"])
    if payload["course_analysis"]["student_id"] != "M001":
        raise ValueError("course_analysis.student_id tidak cocok dengan profil mock")
    return load_mock("planning_result.json")  # type: ignore[return-value]


def validate_study_plan(
    payload: ValidationInput, *, simulate_invalid: bool = False
) -> ValidationOutput:
    """Stub Validation Agent.

    simulate_invalid=True memuat skenario kelas dibatalkan (fixture kedua).
    Flag ini hanya untuk tes; bukan parameter wajib kontrak utama.
    """
    _check_student(payload["student_id"])
    if payload["profile"]["student_id"] != payload["student_id"]:
        raise ValueError("student_id pada profil dan payload berbeda")
    if not payload["plan"]["plan_id"].startswith("PLAN001"):
        raise ValueError("Stub hanya menyediakan fixture PLAN001")
    filename = "validation_invalid_result.json" if simulate_invalid else "validation_result.json"
    result = load_mock(filename)
    result["data"]["plan_id"] = payload["plan"]["plan_id"]
    result["data"]["total_sks_checked"] = payload["plan"]["total_sks"]
    target_courses = payload.get("credit_check_target_courses", [])
    if target_courses:
        result["data"]["graduation_credit_validation"] = {
            "status": "unknown",
            "rules_official": False,
            "target_courses": target_courses,
            "total_credits_satisfied": None,
            "required_course_credits_satisfied": None,
            "elective_credits_satisfied": None,
            "limitations": [
                "Stub validator tidak menghitung pemenuhan SKS kelulusan.",
                "Aturan dan data kurikulum yang tersedia hanya simulasi/parsial.",
            ],
        }
    return result  # type: ignore[return-value]


def provide_advice(payload: AdvisorInput) -> AdvisorOutput:
    """Stub Advisor Agent: fixture saat analysis_type='what_if'."""
    _check_student(payload["student_id"])
    if payload["profile"]["student_id"] != payload["student_id"]:
        raise ValueError("student_id pada profil dan payload berbeda")
    if payload["analysis_type"] != "what_if":
        raise ValueError("Mock Advisor saat ini hanya tersedia untuk analysis_type='what_if'")
    return load_mock("advisor_result.json")  # type: ignore[return-value]
