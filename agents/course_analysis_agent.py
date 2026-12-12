"""Analyze course eligibility and available classes using local JSON data."""

from datetime import date, datetime
from typing import Any, cast

from schemas import (
    ClassOption,
    CourseData,
    CourseInput,
    CourseOutput,
    EligibleCourse,
    IneligibleCourse,
    Priority,
    TimeSlot,
)
from tools.academic_data import read_records


AGENT_NAME = "course_analysis_agent"
SOURCES = [
    "curriculum.json",
    "course_offerings.json",
    "class_schedules.json",
    "academic_announcements.json",
]
VALID_DAYS = {"senin", "selasa", "rabu", "kamis", "jumat", "sabtu"}
DAY_ORDER = {
    "senin": 0,
    "selasa": 1,
    "rabu": 2,
    "kamis": 3,
    "jumat": 4,
    "sabtu": 5,
}


def _failure(message: str) -> CourseOutput:
    return cast(
        CourseOutput,
        {
            "status": "error",
            "agent": AGENT_NAME,
            "data": None,
            "message": message,
            "sources": SOURCES.copy(),
        },
    )


def _time_slot(schedule: dict[str, Any]) -> TimeSlot:
    day = schedule.get("day")
    start = schedule.get("start_time")
    end = schedule.get("end_time")
    if day not in VALID_DAYS or not isinstance(start, str) or not isinstance(
        end, str
    ):
        raise ValueError("Format hari atau waktu jadwal tidak valid.")
    try:
        start_time = datetime.strptime(start, "%H:%M")
        end_time = datetime.strptime(end, "%H:%M")
    except ValueError as exc:
        raise ValueError("Waktu jadwal harus menggunakan format HH:MM.") from exc
    if start_time >= end_time:
        raise ValueError("Waktu mulai jadwal harus sebelum waktu selesai.")
    return cast(
        TimeSlot,
        {
            "day": day,
            "start_time": start,
            "end_time": end,
        },
    )


def _matches_term(
    row: dict[str, Any], academic_year: str, term: str
) -> bool:
    return (
        row.get("academic_year") == academic_year
        and row.get("term") == term
    )


def _is_cancelled(
    class_id: str,
    academic_year: str,
    term: str,
    announcements: list[dict[str, Any]],
) -> bool:
    return any(
        announcement.get("type") == "class_cancellation"
        and announcement.get("class_id") == class_id
        and announcement.get("applied") is True
        and _matches_term(announcement, academic_year, term)
        for announcement in announcements
    )


def _is_full_by_announcement(
    class_id: str,
    academic_year: str,
    term: str,
    announcements: list[dict[str, Any]],
) -> bool:
    return any(
        announcement.get("type") == "class_full"
        and announcement.get("class_id") == class_id
        and announcement.get("applied") is True
        and _matches_term(announcement, academic_year, term)
        for announcement in announcements
    )


def _prerequisite_groups(course: dict[str, Any]) -> list[list[str]]:
    prerequisites = course.get("prerequisites", [])
    if not isinstance(prerequisites, list):
        raise ValueError(
            f"Prasyarat {course.get('course_code', '')} harus berupa daftar."
        )
    groups: list[list[str]] = []
    for prerequisite in prerequisites:
        if not isinstance(prerequisite, dict):
            raise ValueError("Format kelompok prasyarat tidak valid.")
        alternatives = prerequisite.get("any_of")
        if not isinstance(alternatives, list) or not all(
            isinstance(code, str) for code in alternatives
        ):
            raise ValueError("Daftar any_of prasyarat tidak valid.")
        if not alternatives:
            raise ValueError("Setiap kelompok prasyarat harus memiliki any_of.")
        groups.append(alternatives)
    return groups


def _priority(
    course: dict[str, Any],
    profile: dict[str, Any],
    curriculum_courses: list[dict[str, Any]],
) -> Priority:
    code = course["course_code"]
    if code in profile.get("failed_courses", []):
        return "high"
    if course.get("course_type") == "wajib":
        dependents = sum(
            1
            for candidate in curriculum_courses
            if any(
                code in group
                for group in _prerequisite_groups(candidate)
            )
        )
        # Retakes and courses unlocking multiple follow-up courses are prioritized.
        return "high" if dependents > 1 else "medium"
    if course.get("course_type") == "pilihan":
        return "medium"
    return "low"


def _priority_reason(course: dict[str, Any], profile: dict[str, Any]) -> str:
    code = course["course_code"]
    if code in profile.get("failed_courses", []):
        return "Mata kuliah belum lulus dan perlu diulang."
    groups = _prerequisite_groups(course)
    if groups:
        completed = profile.get("passed_courses", [])
        completed_codes = sorted(
            {code for group in groups for code in group if code in completed}
        )
        if completed_codes:
            return f"Prasyarat {', '.join(completed_codes)} telah lulus"
    return "Tidak memiliki prasyarat pada data simulasi"


def analyze_courses(payload: CourseInput) -> CourseOutput:
    """Return eligible and ineligible courses for the requested semester."""
    try:
        profile = payload["profile"]
        student_id = profile["student_id"]
        academic_year = payload["target_academic_year"]
        term = payload["target_term"]
        if not isinstance(academic_year, str) or not academic_year:
            raise ValueError("target_academic_year wajib diisi.")
        if term not in {"ganjil", "genap", "pendek"}:
            raise ValueError(f"Term akademik tidak valid: {term!r}.")

        curricula = read_records("curriculum.json", "curricula")
        offerings = read_records("course_offerings.json", "offerings")
        schedules = read_records("class_schedules.json", "schedules")
        announcements = read_records(
            "academic_announcements.json", "announcements"
        )

        curriculum_id = profile["curriculum_id"]
        curriculum = next(
            (row for row in curricula if row.get("curriculum_id") == curriculum_id),
            None,
        )
        if curriculum is None:
            return _failure(f"Kurikulum {curriculum_id!r} tidak ditemukan.")
        courses = curriculum.get("courses")
        if not isinstance(courses, list):
            raise ValueError("Daftar mata kuliah kurikulum tidak valid.")

        passed = profile.get("passed_courses")
        failed = profile.get("failed_courses")
        if not isinstance(passed, list) or not all(
            isinstance(code, str) for code in passed
        ):
            raise ValueError("profile.passed_courses tidak valid.")
        if not isinstance(failed, list) or not all(
            isinstance(code, str) for code in failed
        ):
            raise ValueError("profile.failed_courses tidak valid.")

        eligible: list[EligibleCourse] = []
        ineligible: list[IneligibleCourse] = []
        for course in courses:
            if not isinstance(course, dict):
                raise ValueError("Format mata kuliah kurikulum tidak valid.")
            course_code = course.get("course_code")
            credits = course.get("credits")
            if not isinstance(course_code, str) or isinstance(credits, bool) or not isinstance(
                credits, int
            ):
                raise ValueError("course_code atau credits pada kurikulum tidak valid.")

            if course_code in passed:
                continue

            matching_offerings = [
                offering
                for offering in offerings
                if offering.get("course_code") == course_code
                and _matches_term(offering, academic_year, term)
            ]
            if not matching_offerings:
                continue

            missing_groups = [
                group
                for group in _prerequisite_groups(course)
                if not any(code in passed for code in group)
            ]
            if missing_groups:
                missing = [
                    " atau ".join(group) if len(group) > 1 else group[0]
                    for group in missing_groups
                ]
                ineligible.append(
                    {
                        "course_code": course_code,
                        "reason_code": "prerequisite_missing",
                        "reason": f"Belum lulus {'; '.join(missing)}",
                    }
                )
                continue

            available_classes: list[ClassOption] = []
            active_classes = 0
            full_classes = 0
            missing_schedule = False
            for offering in matching_offerings:
                classes = offering.get("classes")
                if not isinstance(classes, list):
                    raise ValueError(
                        f"Daftar kelas {course_code} tidak valid."
                    )
                for offered_class in classes:
                    if not isinstance(offered_class, dict):
                        raise ValueError(f"Format kelas {course_code} tidak valid.")
                    class_id = offered_class.get("class_id")
                    if not isinstance(class_id, str):
                        raise ValueError(f"class_id untuk {course_code} tidak valid.")
                    if _is_cancelled(
                        class_id, academic_year, term, announcements
                    ):
                        continue
                    status = offered_class.get("status")
                    if status not in {"open", "full"}:
                        continue
                    if _is_full_by_announcement(
                        class_id, academic_year, term, announcements
                    ):
                        status = "full"

                    capacity = offered_class.get("capacity")
                    enrolled = offered_class.get("enrolled")
                    if any(
                        isinstance(value, bool) or not isinstance(value, int)
                        for value in (capacity, enrolled)
                    ) or capacity < 0 or enrolled < 0 or enrolled > capacity:
                        raise ValueError(
                            f"Kapasitas atau jumlah peserta kelas {class_id} tidak valid."
                        )
                    active_classes += 1
                    seats = capacity - enrolled
                    if status == "full" or seats <= 0:
                        full_classes += 1
                        continue

                    class_schedules = [
                        schedule
                        for schedule in schedules
                        if schedule.get("class_id") == class_id
                        and _matches_term(schedule, academic_year, term)
                    ]
                    if not class_schedules:
                        missing_schedule = True
                        continue
                    class_schedules.sort(
                        key=lambda row: (
                            DAY_ORDER.get(row.get("day"), 6),
                            row.get("start_time", ""),
                        )
                    )
                    available_classes.append(
                        {
                            "class_id": class_id,
                            "available_seats": seats,
                            "schedule": [
                                _time_slot(schedule) for schedule in class_schedules
                            ],
                        }
                    )

            if not available_classes:
                if missing_schedule:
                    reason_code = "data_missing"
                    reason = f"Jadwal kelas {course_code} belum tersedia."
                elif active_classes and full_classes == active_classes:
                    reason_code = "quota_full"
                    reason = f"Semua kelas {course_code} sudah penuh."
                else:
                    reason_code = "not_offered"
                    reason = (
                        f"Tidak ada kelas {course_code} yang masih dibuka "
                        "setelah status kelas dan pengumuman diperiksa."
                    )
                ineligible.append(
                    {
                        "course_code": course_code,
                        "reason_code": reason_code,
                        "reason": reason,
                    }
                )
                continue

            priority = _priority(course, profile, courses)
            eligible.append(
                {
                    "course_code": course_code,
                    "credits": credits,
                    "priority": priority,
                    "reason": _priority_reason(course, profile),
                    "available_classes": available_classes,
                }
            )

        priority_order = {"high": 0, "medium": 1, "low": 2}
        eligible.sort(
            key=lambda course: (
                priority_order[course["priority"]],
                course["course_code"],
            )
        )
        ineligible.sort(key=lambda course: course["course_code"])

        data: CourseData = {
            "student_id": student_id,
            "eligible_courses": eligible,
            "ineligible_courses": ineligible,
            "data_as_of": max(
                (
                    announcement["date"]
                    for announcement in announcements
                    if isinstance(announcement.get("date"), str)
                ),
                default=date.today().isoformat(),
            ),
        }
        partial_catalog = curriculum.get("catalog_scope") == "partial_demo"
        return {
            "status": "success",
            "agent": AGENT_NAME,
            "data": data,
            "message": (
                "Analisis hanya mencakup katalog simulasi parsial dan penawaran "
                "yang tercatat; periksa data akademik terbaru sebelum mengambil "
                "keputusan."
                if partial_catalog
                else None
            ),
            "sources": SOURCES.copy(),
        }
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _failure(f"Data analisis mata kuliah tidak dapat diproses: {exc}")
