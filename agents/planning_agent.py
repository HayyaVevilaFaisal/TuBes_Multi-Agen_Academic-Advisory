from __future__ import annotations

from schemas import PlanningData, PlanningInput, PlanningOutput, Status
from tools.planning_tools import (
    build_graduation_projection,
    build_semester_plan_alternatives,
    infer_target_period,
)


def _response(
    status: Status,
    data: PlanningData | None,
    message: str | None,
    sources: list[str],
) -> PlanningOutput:
    return {
        "status": status,
        "agent": "planning_agent",
        "data": data,
        "message": message,
        "sources": sources,
    }


def generate_study_plan(payload: PlanningInput) -> PlanningOutput:
    """Generate plans using the PlanningInput and PlanningOutput contracts."""
    profile = payload.get("profile")
    course_analysis = payload.get("course_analysis")
    preferences = payload.get("preferences")
    if not profile or not course_analysis or not preferences:
        return _response(
            "error",
            None,
            "ProfileData, CourseData, dan Preferences wajib tersedia.",
            [],
        )

    student_id = profile.get("student_id")
    if not student_id or course_analysis.get("student_id") != student_id:
        return _response(
            "error",
            None,
            "student_id pada profil dan analisis mata kuliah harus sama.",
            [],
        )
    if payload.get("planning_mode") not in {"semester", "graduation"}:
        return _response(
            "error",
            None,
            "planning_mode harus bernilai 'semester' atau 'graduation'.",
            [],
        )

    target_period = infer_target_period(course_analysis)
    if target_period is None:
        return _response(
            "needs_clarification",
            None,
            "Tahun akademik dan semester target tidak dapat ditentukan secara unik dari kelas eligible.",
            ["course_offerings.json"],
        )
    academic_year, term = target_period

    alternatives, assumptions = build_semester_plan_alternatives(
        profile,
        course_analysis,
        preferences,
        academic_year,
        term,
        payload.get("revision_feedback", []),
    )
    graduation_plan = None
    sources = ["course_offerings.json"]
    if payload["planning_mode"] == "graduation":
        graduation_plan, graduation_sources = build_graduation_projection(
            profile, preferences
        )
        sources.extend(graduation_sources)
        assumptions.extend(graduation_plan["assumptions"])

    return _response(
        "success",
        {
            "student_id": student_id,
            "semester_plans": alternatives,
            "graduation_plan": graduation_plan,
            "assumptions": assumptions,
        },
        None,
        list(dict.fromkeys(sources)),
    )
