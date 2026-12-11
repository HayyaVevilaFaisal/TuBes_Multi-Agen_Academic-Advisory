from __future__ import annotations

import json
from typing import Any

from tools.academic_data import current_data_dir

_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
_DAYS = {"senin", "selasa", "rabu", "kamis", "jumat", "sabtu"}


def load_json(filename: str) -> Any:
    """Load a project data file, surfacing missing or malformed data."""
    path = current_data_dir() / filename
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _time_to_minutes(time_str: str) -> int:
    try:
        hour_text, minute_text = time_str.split(":")
        hour, minute = int(hour_text), int(minute_text)
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError(f"Waktu harus menggunakan format HH:MM: {time_str!r}") from error
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError(f"Waktu di luar rentang yang valid: {time_str!r}")
    return hour * 60 + minute


def schedules_conflict(slot_a: dict[str, Any], slot_b: dict[str, Any]) -> bool:
    """Return whether two valid weekday time slots overlap."""
    day_a = str(slot_a.get("day", "")).lower()
    day_b = str(slot_b.get("day", "")).lower()
    if day_a not in _DAYS or day_b not in _DAYS:
        raise ValueError("Hari jadwal tidak sesuai dengan schemas.Day.")
    if day_a != day_b:
        return False

    start_a = _time_to_minutes(slot_a.get("start_time"))
    end_a = _time_to_minutes(slot_a.get("end_time"))
    start_b = _time_to_minutes(slot_b.get("start_time"))
    end_b = _time_to_minutes(slot_b.get("end_time"))
    if start_a >= end_a or start_b >= end_b:
        raise ValueError("Waktu mulai jadwal harus sebelum waktu selesai.")
    return start_a < end_b and start_b < end_a


def _overlaps_any(
    candidate_slots: list[dict[str, Any]],
    occupied_slots: list[dict[str, Any]],
) -> bool:
    return any(
        schedules_conflict(candidate, occupied)
        for candidate in candidate_slots
        for occupied in occupied_slots
    )


def _violates_preferences(
    slots: list[dict[str, Any]], preferences: dict[str, Any]
) -> bool:
    if not preferences.get("strict_schedule", False):
        return False

    preferred_days = {
        str(day).lower() for day in preferences.get("preferred_days", [])
    }
    unavailable_times = preferences.get("unavailable_times", [])
    for slot in slots:
        day = str(slot.get("day", "")).lower()
        if preferred_days and day not in preferred_days:
            return True
        if _overlaps_any([slot], unavailable_times):
            return True
    return False


def infer_target_period(
    course_analysis: dict[str, Any],
) -> tuple[str, str] | None:
    """Infer a unique target period from offered classes in the supplied analysis."""
    eligible_courses = course_analysis.get("eligible_courses", [])
    eligible_class_ids = {
        option.get("class_id")
        for course in eligible_courses
        for option in course.get("available_classes", [])
        if option.get("class_id")
    }
    if not eligible_class_ids:
        return None

    offerings_data = load_json("course_offerings.json")
    periods = {
        (offering.get("academic_year"), offering.get("term"))
        for offering in offerings_data.get("offerings", [])
        if any(
            class_option.get("class_id") in eligible_class_ids
            for class_option in offering.get("classes", [])
        )
    }
    if len(periods) != 1:
        return None
    academic_year, term = next(iter(periods))
    if not isinstance(academic_year, str) or term not in {
        "ganjil",
        "genap",
        "pendek",
    }:
        return None
    return academic_year, term


def _select_classes(
    eligible_courses: list[dict[str, Any]],
    *,
    profile: dict[str, Any],
    preferences: dict[str, Any],
    revision_feedback: list[dict[str, Any]],
    sks_cap: int,
    plan_id: str,
    academic_year: str,
    term: str,
) -> dict[str, Any]:
    passed_courses = set(profile.get("passed_courses", []))
    failed_courses = set(profile.get("failed_courses", []))
    required_courses = set(profile.get("incomplete_required_courses", []))
    requested_courses = set(preferences.get("requested_courses", []))
    max_days = preferences.get("max_class_days_per_week")
    if max_days is not None and (
        isinstance(max_days, bool)
        or not isinstance(max_days, int)
        or not 1 <= max_days <= 6
    ):
        raise ValueError("max_class_days_per_week harus berupa integer antara 1 dan 6.")
    blocked_classes = {
        class_id
        for violation in revision_feedback
        if violation.get("code") in {"not_offered", "quota_full", "schedule_conflict"}
        for class_id in violation.get("class_ids", [])
    }
    blocked_courses = {
        course_code
        for violation in revision_feedback
        if violation.get("code") in {"prerequisite", "academic_rule"}
        for course_code in violation.get("course_codes", [])
    }
    occupied_slots: list[dict[str, Any]] = []
    selected_courses: list[dict[str, Any]] = []
    total_sks = 0

    def sort_key(course: dict[str, Any]) -> tuple[int, int, int, int, str]:
        code = str(course.get("course_code", ""))
        retake_priority = 0 if code in failed_courses else 1
        requested_priority = 0 if code in requested_courses else 1
        required_priority = 0 if code in required_courses else 1
        priority = _PRIORITY_ORDER.get(str(course.get("priority", "")).lower(), 3)
        return retake_priority, requested_priority, required_priority, priority, code

    for course in sorted(eligible_courses, key=sort_key):
        code = course.get("course_code")
        credits = course.get("credits")
        if not isinstance(code, str) or not code:
            continue
        if code in blocked_courses:
            continue
        if not isinstance(credits, int) or credits <= 0:
            continue
        if code in passed_courses or total_sks + credits > sks_cap:
            continue

        chosen_class: dict[str, Any] | None = None
        for class_option in course.get("available_classes", []):
            if class_option.get("class_id") in blocked_classes:
                continue
            seats = class_option.get("available_seats")
            if not isinstance(seats, int) or seats <= 0:
                continue
            slots = class_option.get("schedule", [])
            if _overlaps_any(slots, occupied_slots):
                continue
            if _violates_preferences(slots, preferences):
                continue
            selected_days = {
                str(slot.get("day", "")).lower() for slot in occupied_slots
            }
            candidate_days = {
                str(slot.get("day", "")).lower() for slot in slots
            }
            if max_days is not None and len(selected_days | candidate_days) > max_days:
                continue
            chosen_class = class_option
            break
        if chosen_class is None:
            continue

        selected_courses.append(
            {
                "course_code": code,
                "class_id": chosen_class["class_id"],
                "credits": credits,
            }
        )
        total_sks += credits
        occupied_slots.extend(chosen_class.get("schedule", []))

    selected_codes = {course["course_code"] for course in selected_courses}
    tradeoffs = [
        f"Mata kuliah yang diminta belum dapat dipenuhi: {code}."
        for code in sorted(requested_courses - selected_codes)
    ]
    return {
        "plan_id": plan_id,
        "academic_year": academic_year,
        "term": term,
        "total_sks": total_sks,
        "courses": selected_courses,
        "rationale": (
            "Rencana dibentuk dari mata kuliah eligible, kapasitas kelas, "
            "batas SKS, jadwal, dan preferensi yang diberikan."
        ),
        "tradeoffs": tradeoffs,
    }


def build_semester_plan_alternatives(
    profile: dict[str, Any],
    course_analysis: dict[str, Any],
    preferences: dict[str, Any],
    academic_year: str,
    term: str,
    revision_feedback: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Build schema-shaped semester alternatives from CourseData and Preferences."""
    max_sks = profile.get("max_sks")
    preferred_credits = preferences.get("preferred_credits")
    if not isinstance(max_sks, int) or max_sks <= 0:
        raise ValueError("ProfileData.max_sks harus berupa bilangan positif.")
    if not isinstance(preferred_credits, int) or preferred_credits <= 0:
        raise ValueError("Preferences.preferred_credits harus berupa bilangan positif.")
    if term not in {"ganjil", "genap", "pendek"}:
        raise ValueError("Term harus sesuai dengan schemas.py.")

    target_sks = min(max_sks, preferred_credits)
    revision_feedback = revision_feedback or []
    eligible_courses = course_analysis.get("eligible_courses", [])
    if not isinstance(eligible_courses, list):
        raise ValueError("CourseData.eligible_courses harus berupa list.")

    alternatives: list[dict[str, Any]] = []
    caps = [target_sks, min(target_sks, max(1, target_sks - 3))]
    for index, cap in enumerate(dict.fromkeys(caps), start=1):
        alternatives.append(
            _select_classes(
                eligible_courses,
                profile=profile,
                preferences=preferences,
                revision_feedback=revision_feedback,
                sks_cap=cap,
                plan_id=f"PLAN-{profile['student_id']}-{index}",
                academic_year=academic_year,
                term=term,
            )
        )
    if not alternatives:
        alternatives.append(
            _select_classes(
                eligible_courses,
                profile=profile,
                preferences=preferences,
                revision_feedback=revision_feedback,
                sks_cap=target_sks,
                plan_id=f"PLAN-{profile['student_id']}-1",
                academic_year=academic_year,
                term=term,
            )
        )

    max_days = preferences.get("max_class_days_per_week")
    if max_days is not None:
        relaxed_preferences = {**preferences, "max_class_days_per_week": None}
        relaxed_plan = _select_classes(
            eligible_courses,
            profile=profile,
            preferences=relaxed_preferences,
            revision_feedback=revision_feedback,
            sks_cap=target_sks,
            plan_id=f"PLAN-{profile['student_id']}-FLEX",
            academic_year=academic_year,
            term=term,
        )
        strict_course_ids = {
            (course["course_code"], course["class_id"])
            for course in alternatives[0]["courses"]
        }
        relaxed_course_ids = {
            (course["course_code"], course["class_id"])
            for course in relaxed_plan["courses"]
        }
        if relaxed_course_ids != strict_course_ids:
            relaxed_plan["tradeoffs"].append(
                f"Alternatif ini melonggarkan batas {max_days} hari kuliah per minggu."
            )
            alternatives.append(relaxed_plan)

    assumptions = [
        "Rencana hanya menggunakan kelas dan ketersediaan yang diberikan oleh Course Analysis.",
        "Schemas.EligibleCourse tidak menyediakan kategori wajib/pilihan; pemenuhan kategori SKS tidak dapat disimpulkan.",
    ]
    return alternatives, assumptions


def build_graduation_projection(
    profile: dict[str, Any],
    preferences: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Project only known outstanding required courses; never infer graduation feasibility."""
    current_semester = profile.get("current_semester")
    max_sks = profile.get("max_sks")
    target_semester = preferences.get("graduation_target_semester")
    if not isinstance(current_semester, int) or current_semester < 0:
        raise ValueError("ProfileData.current_semester harus berupa bilangan non-negatif.")
    if not isinstance(max_sks, int) or max_sks <= 0:
        raise ValueError("ProfileData.max_sks harus berupa bilangan positif.")
    if not isinstance(target_semester, int) or target_semester < current_semester:
        target_semester = current_semester

    curriculum_data = load_json("curriculum.json")
    curricula = curriculum_data.get("curricula", [])
    curriculum_id = profile.get("curriculum_id")
    matching_curriculum = next(
        (
            item
            for item in curricula
            if item.get("curriculum_id") == curriculum_id
        ),
        None,
    )
    curriculum_courses = (
        matching_curriculum.get("courses", []) if matching_curriculum else []
    )
    credits_by_code = {
        course.get("course_code"): course.get("credits")
        for course in curriculum_courses
        if course.get("course_code") and isinstance(course.get("credits"), int)
    }
    outstanding = list(dict.fromkeys(profile.get("incomplete_required_courses", [])))
    known_courses = [
        (code, credits_by_code[code])
        for code in outstanding
        if code in credits_by_code
    ]

    semesters: list[dict[str, Any]] = []
    course_codes: list[str] = []
    estimated_sks = 0
    for code, credits in known_courses:
        if estimated_sks and estimated_sks + credits > max_sks:
            semesters.append(
                {
                    "semester_number": current_semester + len(semesters) + 1,
                    "course_codes": course_codes,
                    "estimated_sks": estimated_sks,
                    "assumption": "Pengelompokan berdasarkan SKS maksimum; ketersediaan masa depan belum diketahui.",
                }
            )
            course_codes = []
            estimated_sks = 0
        course_codes.append(code)
        estimated_sks += credits
    if course_codes:
        semesters.append(
            {
                "semester_number": current_semester + len(semesters) + 1,
                "course_codes": course_codes,
                "estimated_sks": estimated_sks,
                "assumption": "Hanya mata kuliah wajib yang tercatat dan SKS-nya tersedia di katalog.",
            }
        )

    missing_course_codes = [code for code in outstanding if code not in credits_by_code]
    risks = [
        "Katalog kurikulum bersifat parsial; mata kuliah yang tercatat belum membuktikan seluruh syarat kelulusan.",
        "Aturan SKS yang tersedia bersifat simulasi dan belum resmi.",
        "Penawaran semester mendatang hanya tersedia untuk sebagian mata kuliah.",
    ]
    rules_data = load_json("academic_rules.json")
    rules = rules_data.get("academic_rules", [])
    matching_rules = next(
        (
            rule
            for rule in rules
            if isinstance(rule, dict) and rule.get("curriculum_id") == curriculum_id
        ),
        None,
    )
    minimum_credits = (
        matching_rules.get("minimum_graduation_credits")
        if matching_rules
        else None
    )
    total_passed = profile.get("total_credits_passed")
    semesters_to_target = max(0, target_semester - current_semester)
    if (
        isinstance(minimum_credits, int)
        and isinstance(total_passed, int)
        and not isinstance(total_passed, bool)
    ):
        remaining_credits = max(0, minimum_credits - total_passed)
        maximum_capacity = semesters_to_target * max_sks
        capacity_result = (
            "secara aritmetis masih dalam batas kapasitas SKS"
            if remaining_credits <= maximum_capacity
            else "melebihi kapasitas SKS maksimum"
        )
        risks.append(
            f"Pemeriksaan kapasitas saja: sekitar {remaining_credits} SKS tersisa "
            f"dari minimum aturan; kapasitas maksimum sampai target {maximum_capacity} "
            f"SKS. Beban ini {capacity_result}, tetapi bukan bukti kelayakan lulus."
        )
    if missing_course_codes:
        risks.append(
            "SKS tidak diketahui untuk mata kuliah: " + ", ".join(missing_course_codes) + "."
        )
    if profile.get("graduation_requirements_remaining"):
        risks.append(
            "Persyaratan kelulusan yang belum dipetakan: "
            + ", ".join(profile["graduation_requirements_remaining"])
            + "."
        )

    projection = {
        "target_semester": target_semester,
        "estimated_graduation_semester": None,
        "feasible": None,
        "semesters": semesters,
        "risks": risks,
        "assumptions": [
            "Proyeksi hanya memuat mata kuliah wajib belum selesai yang diketahui dari ProfileData.",
            "Kelayakan dan semester kelulusan tidak dapat dipastikan dari katalog parsial dan tanpa data penawaran masa depan.",
        ],
    }
    return projection, ["curriculum.json"]
