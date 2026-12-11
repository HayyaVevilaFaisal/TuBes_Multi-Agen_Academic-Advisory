"""Build a student's academic profile from the local academic JSON data."""

from typing import Any, cast

from schemas import ProfileData, ProfileInput, ProfileOutput, Status
from tools.academic_data import read_records


AGENT_NAME = "profile_agent"
SOURCES = [
    "students.json",
    "academic_records.json",
    "curriculum.json",
    "academic_rules.json",
]


def _failure(status: Status, message: str) -> ProfileOutput:
    return cast(
        ProfileOutput,
        {
            "status": status,
            "agent": AGENT_NAME,
            "data": None,
            "message": message,
            "sources": SOURCES.copy(),
        },
    )


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} harus berupa angka.")
    return float(value)


def _max_credits(latest_ips: float, rules: dict[str, Any]) -> int:
    limits = rules.get("credit_limits")
    if not isinstance(limits, list) or not limits:
        raise ValueError("Aturan batas SKS tidak tersedia.")

    for limit in limits:
        if not isinstance(limit, dict):
            raise ValueError("Format aturan batas SKS tidak valid.")

        minimum = _number(limit.get("min_ips"), "min_ips")
        below = limit.get("max_ips_exclusive")
        through = limit.get("max_ips_inclusive")
        matches_upper_bound = (
            isinstance(below, (int, float)) and latest_ips < below
        ) or (isinstance(through, (int, float)) and latest_ips <= through)
        if latest_ips >= minimum and matches_upper_bound:
            maximum = limit.get("max_credits")
            if isinstance(maximum, bool) or not isinstance(maximum, int):
                raise ValueError("max_credits harus berupa bilangan bulat.")
            return maximum

    raise ValueError(f"Tidak ada batas SKS yang sesuai untuk IPS {latest_ips:g}.")


def analyze_profile(payload: ProfileInput) -> ProfileOutput:
    """Return passed/failed courses and credit limits for one student."""
    try:
        student_id = payload["student_id"]
        if not isinstance(student_id, str) or not student_id:
            raise ValueError("student_id wajib diisi.")
        if not isinstance(payload["target_academic_year"], str) or not payload[
            "target_academic_year"
        ]:
            raise ValueError("target_academic_year wajib diisi.")
        if payload["target_term"] not in {"ganjil", "genap", "pendek"}:
            raise ValueError("target_term tidak valid.")
        students = read_records("students.json", "students")
        records = read_records("academic_records.json", "academic_records")
        curricula = read_records("curriculum.json", "curricula")
        rulesets = read_records("academic_rules.json", "academic_rules")

        student = next(
            (row for row in students if row.get("student_id") == student_id),
            None,
        )
        if student is None:
            return _failure("error", f"Mahasiswa {student_id} tidak ditemukan.")

        record = next(
            (row for row in records if row.get("student_id") == student_id),
            None,
        )
        if record is None:
            return _failure(
                "needs_clarification",
                f"Riwayat akademik mahasiswa {student_id} tidak tersedia.",
            )

        curriculum_id = student.get("curriculum_id")
        curriculum = next(
            (row for row in curricula if row.get("curriculum_id") == curriculum_id),
            None,
        )
        rules = next(
            (row for row in rulesets if row.get("curriculum_id") == curriculum_id),
            None,
        )
        if curriculum is None or rules is None:
            return _failure(
                "error",
                f"Kurikulum atau aturan akademik {curriculum_id!r} tidak tersedia.",
            )

        latest_ips_value = record.get("latest_ips")
        if latest_ips_value is None:
            return _failure(
                "needs_clarification",
                "IPS terakhir diperlukan untuk menentukan batas SKS; "
                "mohon lengkapi riwayat akademik.",
            )
        latest_ips = _number(latest_ips_value, "latest_ips")
        if not 0 <= latest_ips <= 4:
            raise ValueError("latest_ips harus berada pada rentang 0 sampai 4.")

        semesters = record.get("semesters")
        if not isinstance(semesters, list):
            raise ValueError("Riwayat semester harus berupa daftar.")
        passing_grades = rules.get("passing_grades")
        if not isinstance(passing_grades, list) or not all(
            isinstance(grade, str) for grade in passing_grades
        ):
            raise ValueError("Daftar nilai lulus tidak valid.")

        passed: set[str] = set()
        failed_attempts: set[str] = set()
        for semester in semesters:
            if not isinstance(semester, dict) or not isinstance(
                semester.get("courses"), list
            ):
                raise ValueError("Format riwayat mata kuliah tidak valid.")
            for course in semester["courses"]:
                if not isinstance(course, dict):
                    raise ValueError("Format nilai mata kuliah tidak valid.")
                code = course.get("course_code")
                grade = course.get("grade")
                if not isinstance(code, str) or not isinstance(grade, str):
                    raise ValueError(
                        "Setiap nilai harus memiliki course_code dan grade."
                    )
                if grade in passing_grades:
                    passed.add(code)
                else:
                    failed_attempts.add(code)

        courses = curriculum.get("courses")
        if not isinstance(courses, list):
            raise ValueError("Daftar mata kuliah kurikulum tidak valid.")
        required_courses: list[dict[str, Any]] = []
        elective_courses: list[dict[str, Any]] = []
        for course in courses:
            if not isinstance(course, dict) or not isinstance(
                course.get("course_code"), str
            ):
                raise ValueError("Format mata kuliah kurikulum tidak valid.")
            if course.get("course_type") == "wajib":
                required_courses.append(course)
            elif course.get("course_type") == "pilihan":
                elective_courses.append(course)

        incomplete_required = [
            course["course_code"]
            for course in required_courses
            if course["course_code"] not in passed
        ]
        failed = sorted(failed_attempts - passed)

        total_credits = record.get("total_credits_passed")
        if isinstance(total_credits, bool) or not isinstance(total_credits, int):
            raise ValueError("total_credits_passed harus berupa bilangan bulat.")
        graduation_minimum = rules.get("minimum_graduation_credits")
        elective_minimum = rules.get("minimum_elective_credits")
        if any(
            isinstance(value, bool) or not isinstance(value, int)
            for value in (graduation_minimum, elective_minimum)
        ):
            raise ValueError("Persyaratan SKS kelulusan tidak valid.")

        passed_elective_credits = 0
        for course in elective_courses:
            if course["course_code"] in passed:
                credits = course.get("credits")
                if isinstance(credits, bool) or not isinstance(credits, int):
                    raise ValueError(
                        f"SKS mata kuliah {course['course_code']} tidak valid."
                    )
                passed_elective_credits += credits

        remaining: list[str] = []
        if incomplete_required:
            remaining.append("SKS wajib belum terpenuhi")
        if passed_elective_credits < elective_minimum:
            remaining.append("SKS pilihan belum terpenuhi")
        if total_credits < graduation_minimum and not remaining:
            remaining.append("Minimum total SKS kelulusan belum terpenuhi")

        current_semester = student.get("current_semester")
        if isinstance(current_semester, bool) or not isinstance(
            current_semester, int
        ):
            raise ValueError("current_semester harus berupa bilangan bulat.")

        gpa = _number(record.get("gpa"), "gpa")
        if not 0 <= gpa <= 4:
            raise ValueError("gpa harus berada pada rentang 0 sampai 4.")
        if total_credits < 0:
            raise ValueError("total_credits_passed tidak boleh negatif.")
        if current_semester < 1:
            raise ValueError("current_semester harus lebih besar dari 0.")
        if not isinstance(curriculum_id, str) or not curriculum_id:
            raise ValueError("curriculum_id tidak valid.")

        profile: ProfileData = {
            "student_id": student_id,
            "current_semester": current_semester,
            "curriculum_id": curriculum_id,
            "gpa": gpa,
            "latest_ips": latest_ips,
            "total_credits_passed": total_credits,
            "max_sks": _max_credits(latest_ips, rules),
            "passed_courses": sorted(passed),
            "failed_courses": failed,
            "incomplete_required_courses": incomplete_required,
            "graduation_requirements_remaining": remaining,
        }

        partial_data = (
            curriculum.get("catalog_scope") == "partial_demo"
            or record.get("record_scope") == "partial_demo"
        )
        return {
            "status": "success",
            "agent": AGENT_NAME,
            "data": profile,
            "message": (
                "Profil dihitung dari data simulasi parsial; "
                "kredit transfer dan katalog parsial membatasi pemeriksaan "
                "persyaratan kelulusan."
                if partial_data
                else None
            ),
            "sources": SOURCES.copy(),
        }
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _failure("error", f"Data profil tidak dapat diproses: {exc}")
