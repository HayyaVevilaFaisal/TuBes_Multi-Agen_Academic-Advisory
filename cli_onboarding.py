"""Interactive creation of a temporary synthetic student profile for the CLI."""

import json
import math
import re
import shutil
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

from agents.profile_agent import analyze_profile
from tools.academic_data import use_data_dir


_DAYS = ("senin", "selasa", "rabu", "kamis", "jumat", "sabtu")


def _read_collection(data_dir: Path, filename: str, collection: str) -> list[dict[str, Any]]:
    with (data_dir / filename).open("r", encoding="utf-8") as file:
        content = json.load(file)
    if not isinstance(content, dict) or not isinstance(content.get(collection), list):
        raise ValueError(f"{filename} harus memiliki daftar {collection}.")
    items = content[collection]
    if not all(isinstance(item, dict) for item in items):
        raise ValueError(f"Setiap item pada {filename}/{collection} harus berupa objek.")
    return items


def _write_collection(
    data_dir: Path, filename: str, collection: str, items: list[dict[str, Any]]
) -> None:
    path = data_dir / filename
    with path.open("r", encoding="utf-8") as file:
        content = json.load(file)
    content[collection] = items
    with path.open("w", encoding="utf-8") as file:
        json.dump(content, file, ensure_ascii=False, indent=2)
        file.write("\n")


def _prompt_text(
    input_fn: Callable[[str], str], prompt: str, default: str = ""
) -> str:
    value = input_fn(f"{prompt}: ").strip()
    return value or default


def _prompt_int(
    input_fn: Callable[[str], str],
    prompt: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    while True:
        value = input_fn(f"{prompt}: ").strip()
        if not value:
            return default
        try:
            number = int(value)
        except ValueError:
            print("Masukkan bilangan bulat.")
            continue
        if minimum <= number <= maximum:
            return number
        print(f"Masukkan nilai antara {minimum} dan {maximum}.")


def _prompt_float(
    input_fn: Callable[[str], str], prompt: str, default: float
) -> float:
    while True:
        value = input_fn(f"{prompt}: ").strip()
        if not value:
            return default
        try:
            number = float(value)
        except ValueError:
            print("Masukkan angka.")
            continue
        if math.isfinite(number) and 0 <= number <= 4:
            return number
        print("Masukkan nilai antara 0 dan 4.")


def _parse_course_attempts(
    value: str, courses: dict[str, dict[str, Any]], passing_grades: set[str]
) -> list[dict[str, Any]]:
    if not value.strip():
        return []
    attempts: list[dict[str, Any]] = []
    allowed_grades = passing_grades | {"E", "F"}
    for raw_attempt in value.split(","):
        course_code, separator, grade = raw_attempt.strip().partition(":")
        course_code = course_code.strip().upper()
        grade = grade.strip().upper()
        if not separator or course_code not in courses:
            raise ValueError(
                f"Riwayat '{raw_attempt.strip()}' harus memakai kode mata kuliah "
                "yang ada di katalog, dengan format KODE:NILAI."
            )
        if grade not in allowed_grades:
            raise ValueError(
                f"Nilai {grade!r} tidak didukung. Gunakan "
                f"{', '.join(sorted(allowed_grades))}."
            )
        attempts.append(
            {
                "course_code": course_code,
                "grade": grade,
                "credits": courses[course_code]["credits"],
            }
        )
    return attempts


def _parse_days(value: str) -> list[str]:
    days = [day.strip().casefold() for day in value.split(",") if day.strip()]
    invalid = sorted(set(days) - set(_DAYS))
    if invalid:
        raise ValueError(f"Hari tidak dikenal: {', '.join(invalid)}.")
    return list(dict.fromkeys(days))


def _parse_course_codes(value: str) -> list[str]:
    codes = [item.strip().upper() for item in value.split(",") if item.strip()]
    invalid = [code for code in codes if not re.fullmatch(r"[A-Z]{2,}\d{3,}", code)]
    if invalid:
        raise ValueError(f"Kode mata kuliah tidak valid: {', '.join(invalid)}.")
    return list(dict.fromkeys(codes))


def _parse_unavailable_times(value: str) -> list[dict[str, str]]:
    intervals: list[dict[str, str]] = []
    if not value.strip():
        return intervals
    for raw_interval in (item.strip() for item in value.split(";")):
        if not raw_interval:
            continue
        try:
            day, time_range = raw_interval.casefold().split(maxsplit=1)
            start_time, separator, end_time = time_range.partition("-")
            if not separator or day not in _DAYS:
                raise ValueError
            start = datetime.strptime(start_time, "%H:%M")
            end = datetime.strptime(end_time, "%H:%M")
            if start >= end:
                raise ValueError
        except ValueError as error:
            raise ValueError(
                "Format waktu tidak tersedia: gunakan 'jumat 08:00-12:00'; "
                "pisahkan beberapa jadwal dengan titik koma."
            ) from error
        intervals.append(
            {"day": day, "start_time": start_time, "end_time": end_time}
        )
    return intervals


def _prompt_parsed_value(
    input_fn: Callable[[str], str],
    prompt: str,
    parser: Callable[[str], Any],
    default: str = "",
) -> Any:
    while True:
        value = _prompt_text(input_fn, prompt, default)
        try:
            return parser(value)
        except ValueError as error:
            print(error)


def _prompt_yes_no(
    input_fn: Callable[[str], str], prompt: str, default: bool
) -> bool:
    while True:
        value = input_fn(f"{prompt}: ").strip().casefold()
        if not value:
            return default
        if value in {"y", "ya", "yes"}:
            return True
        if value in {"t", "tidak", "n", "no"}:
            return False
        print("Jawab y/ya atau t/tidak.")


def create_temporary_student_data(
    source_data_dir: Path,
    temporary_data_dir: Path,
    input_fn: Callable[[str], str],
) -> str:
    """Copy demo data, add a CLI-entered student, and return its temporary ID."""
    shutil.copytree(source_data_dir, temporary_data_dir)
    curricula = _read_collection(temporary_data_dir, "curriculum.json", "curricula")
    if not curricula:
        raise ValueError("Tidak ada kurikulum demo yang tersedia.")
    curriculum = curricula[0]
    curriculum_id = curriculum.get("curriculum_id")
    courses_list = curriculum.get("courses")
    if not isinstance(curriculum_id, str) or not isinstance(courses_list, list):
        raise ValueError("Data kurikulum demo tidak valid.")
    courses = {
        course["course_code"]: course
        for course in courses_list
        if isinstance(course, dict)
        and isinstance(course.get("course_code"), str)
        and isinstance(course.get("credits"), int)
    }

    rules = next(
        (
            item
            for item in _read_collection(
                temporary_data_dir, "academic_rules.json", "academic_rules"
            )
            if item.get("curriculum_id") == curriculum_id
        ),
        None,
    )
    if not isinstance(rules, dict):
        raise ValueError(f"Aturan akademik untuk {curriculum_id} tidak ditemukan.")
    passing_grades = rules.get("passing_grades")
    if not isinstance(passing_grades, list) or not all(
        isinstance(grade, str) for grade in passing_grades
    ):
        raise ValueError("Daftar nilai lulus pada aturan akademik tidak valid.")

    print(
        "Masukkan data sintetis/anonim saja, jangan gunakan NIM, nama, "
        "atau transkrip mahasiswa asli."
    )
    print("Tekan Enter untuk memakai nilai bawaan; kolom yang bisa kosong boleh dilewati.")
    existing_students = _read_collection(
        temporary_data_dir, "students.json", "students"
    )
    generated_id = f"TMP-{uuid.uuid4().hex[:8].upper()}"
    student_id = generated_id

    current_year = date.today().year
    entry_year = _prompt_int(
        input_fn, "Angkatan masuk (2023 atau lebih baru)", 2024, 2023, current_year
    )
    current_semester = _prompt_int(
        input_fn, "Semester saat ini", 5, 1, int(rules.get("maximum_study_semesters", 14))
    )
    gpa = _prompt_float(input_fn, "IPK", 3.4)
    latest_ips = _prompt_float(input_fn, "IPS terakhir", 3.3)
    transfer_credits = _prompt_int(
        input_fn,
        "SKS transfer/konversi yang sudah diakui (0 jika tidak ada)",
        0,
        0,
        144,
    )

    attempts = _prompt_parsed_value(
        input_fn,
        "Riwayat mata kuliah (format: Kode MK:Nilai, pisahkan dengan koma; "
        "kosong jika belum ada)",
        lambda value: _parse_course_attempts(value, courses, set(passing_grades)),
    )

    passed_codes = {
        attempt["course_code"]
        for attempt in attempts
        if attempt["grade"] in passing_grades
    }
    total_credits_passed = transfer_credits + sum(
        courses[course_code]["credits"] for course_code in passed_codes
    )
    record_semester = max(current_semester - 1, 1)
    academic_year = f"{entry_year}/{entry_year + 1}"

    students = [
        *existing_students,
        {
            "student_id": student_id,
            "name": "Mahasiswa Demo Sementara",
            "program": curriculum.get("program", "Program Demo"),
            "entry_year": entry_year,
            "current_semester": current_semester,
            "curriculum_id": curriculum_id,
            "academic_status": "aktif",
        },
    ]
    records = _read_collection(
        temporary_data_dir, "academic_records.json", "academic_records"
    )
    records.append(
        {
            "student_id": student_id,
            "gpa": gpa,
            "latest_ips": latest_ips,
            "total_credits_passed": total_credits_passed,
            "record_scope": "temporary_cli_demo",
            "notes": (
                "Profil sintetis sementara dari CLI. Riwayat yang dimasukkan "
                "digabung sebagai satu semester simulasi; SKS transfer tidak "
                "memenuhi prasyarat mata kuliah tertentu."
            ),
            "transfer_credits_recognized": transfer_credits,
            "semesters": [
                {
                    "semester": record_semester,
                    "academic_year": academic_year,
                    "term": "genap",
                    "semester_gpa": latest_ips,
                    "credits_taken": sum(
                        attempt["credits"] for attempt in attempts
                    ),
                    "courses": attempts,
                }
            ],
        }
    )
    _write_collection(temporary_data_dir, "students.json", "students", students)
    _write_collection(
        temporary_data_dir, "academic_records.json", "academic_records", records
    )

    with use_data_dir(temporary_data_dir):
        profile_result = analyze_profile(
            {
                "student_id": student_id,
                "target_academic_year": academic_year,
                "target_term": "genap",
            }
        )
    if profile_result.get("status") != "success" or profile_result.get("data") is None:
        raise ValueError(
            profile_result.get("message") or "Profil sintetis tidak dapat dihitung."
        )

    profile = profile_result["data"]
    preferred_credits = _prompt_int(
        input_fn,
        "Beban SKS yang diinginkan (batas berdasarkan IPS saat ini "
        f"{profile['max_sks']} SKS)",
        profile["max_sks"],
        1,
        30,
    )
    target_default = min(max(current_semester, 8), 14)
    graduation_target = _prompt_int(
        input_fn, "Target lulus pada semester", target_default, 1, 14
    )
    career_goal = _prompt_text(input_fn, "Tujuan karier (bisa kosong)", "")
    interests = _prompt_parsed_value(
        input_fn,
        "Minat (pisahkan dengan koma, contoh: AI, Machine Learning)",
        lambda value: [item.strip() for item in value.split(",") if item.strip()],
    )
    preferred_days = _prompt_parsed_value(
        input_fn,
        "Hari kuliah pilihan (pisahkan dengan koma, contoh: senin,selasa)",
        _parse_days,
    )
    unavailable_times = _prompt_parsed_value(
        input_fn,
        "Waktu tidak tersedia (pisahkan dengan ;, contoh: jumat 08:00-12:00;)",
        _parse_unavailable_times,
    )
    strict_schedule = _prompt_yes_no(
        input_fn,
        "Jadikan hari/waktu tersebut batasan wajib?",
        bool(unavailable_times),
    )
    requested_courses = _prompt_parsed_value(
        input_fn,
        "Mata kuliah yang ingin diprioritaskan (kode, pisahkan dengan koma)",
        _parse_course_codes,
    )
    max_days_value = _prompt_int(
        input_fn,
        "Batas maksimal hari kuliah per minggu (0 jika tidak dibatasi)",
        0,
        0,
        6,
    )
    competencies = _prompt_parsed_value(
        input_fn,
        "Kompetensi yang sudah dimiliki (pisahkan dengan koma)",
        lambda value: [item.strip() for item in value.split(",") if item.strip()],
    )

    preferences = _read_collection(
        temporary_data_dir, "student_preferences.json", "preferences"
    )
    preferences.append(
        {
            "student_id": student_id,
            "preferred_credits": preferred_credits,
            "graduation_target_semester": graduation_target,
            "interests": interests,
            "career_goal": career_goal,
            "preferred_days": preferred_days,
            "unavailable_times": unavailable_times,
            "strict_schedule": strict_schedule,
            "requested_courses": requested_courses,
            "max_class_days_per_week": max_days_value or None,
            "competencies": competencies,
        }
    )
    _write_collection(
        temporary_data_dir, "student_preferences.json", "preferences", preferences
    )
    print(
        f"Profil {student_id} siap untuk {curriculum_id}. "
        "Data profil, percakapan, memory, dan log akan dihapus saat CLI ditutup."
    )
    return student_id
