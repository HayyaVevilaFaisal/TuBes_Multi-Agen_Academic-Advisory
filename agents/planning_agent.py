from __future__ import annotations

import json
from typing import Any

from agents.agent_utils import result_text
from schemas import PlanningData, PlanningInput, PlanningOutput, SemesterPlan, Status
from tools.planning_tools import (
    build_graduation_projection,
    build_semester_plan_alternatives,
    infer_target_period,
)

PLANNING_PROMPT = """\
Anda membantu Planning Agent mengurutkan kandidat rencana studi yang sudah
dibuat oleh algoritma Python. Kandidat tersebut adalah satu-satunya rencana
yang boleh dipakai.

Urutkan kandidat berdasarkan kedekatan total SKS dengan preferences.preferred_credits
dan preferred_days yang secara eksplisit diisi mahasiswa. Jangan menyimpulkan hari
pilihan dari jadwal kandidat. Jangan menilai kecocokan minat atau karier karena
konteks kandidat tidak memuat nama/deskripsi mata kuliah atau pemetaan karier.
Jangan membuat penjelasan atau klaim faktual.

Jangan mengubah, menambah, atau menghapus plan_id, mata kuliah, kelas, atau SKS.
Validitas akademik ditentukan oleh Validation Agent. Kembalikan hanya JSON dengan
bentuk {"ranked_plan_ids": ["ID kandidat"]}. Setiap kandidat harus muncul tepat
satu kali. Jangan menambahkan teks di luar JSON.
"""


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


def _call_planning_llm(prompt: str) -> str:
    import httpx
    from ollama import ResponseError
    from strands import Agent

    from config import get_model

    try:
        result = Agent(
            model=get_model(),
            system_prompt=PLANNING_PROMPT,
            callback_handler=None,
        )(prompt)
    except (httpx.HTTPError, ResponseError) as error:
        raise ValueError(f"Ollama gagal membantu Planning Agent: {error}") from error
    return result_text(result)


def _candidate_context(
    plans: list[SemesterPlan], payload: PlanningInput
) -> dict[str, Any]:
    course_context = {
        (course["course_code"], class_option["class_id"]): {
            "priority": course["priority"],
            "reason": course["reason"],
            "schedule": class_option["schedule"],
        }
        for course in payload["course_analysis"]["eligible_courses"]
        for class_option in course["available_classes"]
    }
    candidates = []
    for plan in plans:
        planned_courses = []
        for course in plan["courses"]:
            planned_courses.append(
                {
                    **course,
                    **course_context.get(
                        (course["course_code"], course["class_id"]), {}
                    ),
                }
            )
        candidates.append(
            {
                "plan_id": plan["plan_id"],
                "total_sks": plan["total_sks"],
                "courses": planned_courses,
            }
        )
    return {
        "preferences": payload["preferences"],
        "candidate_plans": candidates,
    }


def _parse_ranked_plan_ids(raw: str, plans: list[SemesterPlan]) -> list[str]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[:-3].strip()

    parsed = json.loads(text)
    if not isinstance(parsed, dict) or set(parsed) != {"ranked_plan_ids"}:
        raise ValueError(
            "Planning LLM harus mengembalikan ranked_plan_ids."
        )

    candidate_ids = [plan["plan_id"] for plan in plans]
    ranked_ids = parsed["ranked_plan_ids"]
    if (
        not isinstance(ranked_ids, list)
        or not all(isinstance(plan_id, str) for plan_id in ranked_ids)
        or len(ranked_ids) != len(candidate_ids)
        or set(ranked_ids) != set(candidate_ids)
    ):
        raise ValueError(
            "Planning LLM hanya boleh mengurutkan setiap kandidat tepat satu kali."
        )

    return ranked_ids


def _ground_plan_review(
    plan: SemesterPlan, payload: PlanningInput
) -> dict[str, Any]:
    actual_sks = plan["total_sks"]
    target_sks = payload["preferences"]["preferred_credits"]
    max_sks = payload["profile"]["max_sks"]
    rationale = (
        f"Rencana berisi {actual_sks} SKS. Target beban yang dimasukkan "
        f"{target_sks} SKS; batas maksimum berdasarkan IPS {max_sks} SKS."
    )
    tradeoffs = list(plan.get("tradeoffs", []))
    if actual_sks < target_sks:
        target_tradeoff = (
            f"Beban rencana {target_sks - actual_sks} SKS di bawah target."
        )
        if not any("di bawah target" in item for item in tradeoffs):
            tradeoffs.append(target_tradeoff)
    elif actual_sks > target_sks:
        tradeoffs.append(
            f"Beban rencana {actual_sks - target_sks} SKS di atas target."
        )
    return {"rationale": rationale, "tradeoffs": tradeoffs}


def _rank_and_explain_plans(
    plans: list[SemesterPlan], payload: PlanningInput
) -> list[SemesterPlan]:
    if not plans:
        return plans

    prompt = json.dumps(_candidate_context(plans, payload), ensure_ascii=False)
    raw_response = _call_planning_llm(prompt)
    try:
        ranked_ids = _parse_ranked_plan_ids(raw_response, plans)
    except ValueError as initial_error:
        candidate_ids = [plan["plan_id"] for plan in plans]
        correction_prompt = (
            f"{prompt}\n\n"
            "Koreksi respons sebelumnya. Respons tersebut ditolak karena: "
            f"{initial_error}\n"
            f"Setiap ID berikut wajib muncul tepat satu kali pada ranked_plan_ids: "
            f"{json.dumps(candidate_ids, ensure_ascii=False)}\n"
            "Jangan menghilangkan kandidat yang mirip. Perbaiki respons sebelumnya "
            "dan kembalikan hanya JSON sesuai kontrak.\n"
            f"Respons sebelumnya:\n{raw_response}"
        )
        corrected_response = _call_planning_llm(correction_prompt)
        try:
            ranked_ids = _parse_ranked_plan_ids(corrected_response, plans)
        except ValueError as correction_error:
            raise ValueError(
                "Planning LLM tetap tidak memenuhi kontrak setelah satu kali "
                f"permintaan koreksi: {correction_error}"
            ) from correction_error

    plans_by_id = {plan["plan_id"]: plan for plan in plans}
    return [
        {
            **plans_by_id[plan_id],
            **_ground_plan_review(plans_by_id[plan_id], payload),
        }
        for plan_id in ranked_ids
    ]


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
    alternatives = _rank_and_explain_plans(alternatives, payload)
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
