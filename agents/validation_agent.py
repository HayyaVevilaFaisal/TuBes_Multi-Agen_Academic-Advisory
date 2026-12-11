from __future__ import annotations

from typing import Any

from schemas import Status, ValidationData, ValidationInput, ValidationOutput
from tools.validation_tools import validate_plan_deterministic

_VALIDATION_SOURCES = [
    "academic_rules.json",
    "curriculum.json",
    "course_offerings.json",
    "class_schedules.json",
    "academic_announcements.json",
]


def _response(
    status: Status,
    data: ValidationData | None,
    message: str | None,
    sources: list[str],
) -> ValidationOutput:
    return {
        "status": status,
        "agent": "validation_agent",
        "data": data,
        "message": message,
        "sources": sources,
    }


def validate_study_plan(payload: ValidationInput) -> ValidationOutput:
    """Validate a SemesterPlan using the ValidationInput/Output contracts."""
    student_id = payload.get("student_id")
    profile = payload.get("profile")
    plan = payload.get("plan")
    target_academic_year = payload.get("target_academic_year")
    target_term = payload.get("target_term")
    if not student_id or not profile or not plan:
        return _response(
            "error",
            None,
            "student_id, ProfileData, dan SemesterPlan wajib tersedia.",
            [],
        )
    if profile.get("student_id") != student_id:
        return _response(
            "error",
            None,
            "student_id pada profil dan ValidationInput harus sama.",
            [],
        )
    if not isinstance(target_academic_year, str) or not target_academic_year:
        return _response(
            "error",
            None,
            "target_academic_year wajib berupa string yang tidak kosong.",
            [],
        )
    if target_term not in {"ganjil", "genap", "pendek"}:
        return _response(
            "error",
            None,
            "target_term harus bernilai ganjil, genap, atau pendek.",
            [],
        )
    if (
        plan.get("academic_year") != target_academic_year
        or plan.get("term") != target_term
    ):
        return _response(
            "error",
            None,
            "Periode pada SemesterPlan harus sama dengan periode target validasi.",
            [],
        )

    validation_data: dict[str, Any] = validate_plan_deterministic(
        plan=plan,
        profile=profile,
        target_academic_year=target_academic_year,
        target_term=target_term,
    )
    return _response(
        "success",
        validation_data,
        None,
        _VALIDATION_SOURCES.copy(),
    )
