from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tools.planning_tools import load_json, schedules_conflict


def _append_violation(
    violations: list[dict[str, Any]],
    code: str,
    message: str,
    course_codes: list[str] | None = None,
    class_ids: list[str] | None = None,
) -> None:
    violations.append(
        {
            "code": code,
            "message": message,
            "course_codes": course_codes or [],
            "class_ids": class_ids or [],
        }
    )


def _academic_rule_for(profile: dict[str, Any]) -> dict[str, Any] | None:
    rules_data = load_json("academic_rules.json")
    rules = rules_data.get("academic_rules", [])
    return next(
        (
            rule
            for rule in rules
            if rule.get("curriculum_id") == profile.get("curriculum_id")
        ),
        None,
    )


def _curriculum_for(profile: dict[str, Any]) -> dict[str, Any] | None:
    curriculum_data = load_json("curriculum.json")
    curricula = curriculum_data.get("curricula", [])
    return next(
        (
            curriculum
            for curriculum in curricula
            if curriculum.get("curriculum_id") == profile.get("curriculum_id")
        ),
        None,
    )


def _maximum_credits(
    profile: dict[str, Any],
    academic_rule: dict[str, Any] | None,
    violations: list[dict[str, Any]],
) -> int | None:
    profile_limit = profile.get("max_sks")
    latest_ips = profile.get("latest_ips")
    if not isinstance(profile_limit, int) or profile_limit <= 0:
        _append_violation(
            violations,
            "data_missing",
            "Batas SKS pada ProfileData tidak tersedia atau tidak valid.",
        )
        profile_limit = None

    rule_limit: int | None = None
    credit_limits = academic_rule.get("credit_limits", []) if academic_rule else []
    if isinstance(latest_ips, (int, float)):
        for credit_limit in credit_limits:
            min_ips = credit_limit.get("min_ips")
            max_exclusive = credit_limit.get("max_ips_exclusive")
            max_inclusive = credit_limit.get("max_ips_inclusive")
            if not isinstance(min_ips, (int, float)) or latest_ips < min_ips:
                continue
            if isinstance(max_exclusive, (int, float)) and latest_ips >= max_exclusive:
                continue
            if isinstance(max_inclusive, (int, float)) and latest_ips > max_inclusive:
                continue
            value = credit_limit.get("max_credits")
            if isinstance(value, int) and value > 0:
                rule_limit = value
                break
    if rule_limit is None:
        _append_violation(
            violations,
            "data_missing",
            "Batas SKS berdasarkan IPS tidak dapat ditentukan dari aturan yang tersedia.",
        )
    limits = [limit for limit in (profile_limit, rule_limit) if limit is not None]
    return min(limits) if limits else None


def _prerequisite_groups(prerequisites: Any) -> list[list[str]]:
    groups: list[list[str]] = []
    if not isinstance(prerequisites, list):
        return groups
    for requirement in prerequisites:
        if isinstance(requirement, str):
            groups.append([requirement])
        elif isinstance(requirement, dict):
            any_of = requirement.get("any_of", [])
            if isinstance(any_of, list) and all(
                isinstance(code, str) for code in any_of
            ):
                groups.append(any_of)
    return groups


def validate_plan_deterministic(
    plan: dict[str, Any],
    profile: dict[str, Any],
    target_academic_year: str,
    target_term: str,
) -> dict[str, Any]:
    """Validate a SemesterPlan and return the ValidationData contract."""
    violations: list[dict[str, Any]] = []
    rule = _academic_rule_for(profile)
    curriculum = _curriculum_for(profile)

    if rule is None:
        _append_violation(
            violations,
            "data_missing",
            "Aturan akademik untuk kurikulum mahasiswa tidak tersedia.",
        )
    elif rule.get("is_official") is not True:
        _append_violation(
            violations,
            "data_missing",
            "Aturan akademik belum berstatus resmi; validasi tidak dapat dianggap sebagai bukti kelulusan.",
        )
    if curriculum is None:
        _append_violation(
            violations,
            "data_missing",
            "Kurikulum mahasiswa tidak ditemukan.",
        )
    elif curriculum.get("catalog_scope") != "complete":
        _append_violation(
            violations,
            "data_missing",
            "Katalog kurikulum tidak lengkap; validasi akademik tidak dapat dianggap menyeluruh.",
        )

    maximum_credits = _maximum_credits(profile, rule, violations)
    courses = plan.get("courses", [])
    total_sks = sum(
        course.get("credits", 0)
        for course in courses
        if isinstance(course.get("credits"), int)
    )
    if maximum_credits is not None and total_sks > maximum_credits:
        _append_violation(
            violations,
            "sks_limit",
            f"Total SKS ({total_sks}) melebihi batas SKS yang berlaku ({maximum_credits}).",
            [course.get("course_code", "") for course in courses],
            [course.get("class_id", "") for course in courses],
        )

    curriculum_courses = {
        course.get("course_code"): course
        for course in (curriculum.get("courses", []) if curriculum else [])
        if course.get("course_code")
    }
    passed_courses = set(profile.get("passed_courses", []))
    for course in courses:
        code = course.get("course_code", "")
        course_info = curriculum_courses.get(code)
        if course_info is None:
            _append_violation(
                violations,
                "data_missing",
                f"Informasi kurikulum untuk mata kuliah {code or '(tidak diketahui)'} tidak tersedia.",
                [code] if code else [],
                [course.get("class_id", "")] if course.get("class_id") else [],
            )
            continue
        unmet_groups = [
            group
            for group in _prerequisite_groups(course_info.get("prerequisites", []))
            if group and not set(group).intersection(passed_courses)
        ]
        if unmet_groups:
            requirements = [" atau ".join(group) for group in unmet_groups]
            _append_violation(
                violations,
                "prerequisite",
                f"Prasyarat {code} belum terpenuhi: {'; '.join(requirements)}.",
                [code],
                [course.get("class_id", "")] if course.get("class_id") else [],
            )

    offerings_data = load_json("course_offerings.json")
    offerings = [
        offering
        for offering in offerings_data.get("offerings", [])
        if offering.get("academic_year") == target_academic_year
        and offering.get("term") == target_term
    ]
    offering_by_class: dict[str, tuple[str, dict[str, Any]]] = {}
    offered_courses: set[str] = set()
    for offering in offerings:
        code = offering.get("course_code")
        if code:
            offered_courses.add(code)
        for class_option in offering.get("classes", []):
            class_id = class_option.get("class_id")
            if class_id:
                offering_by_class[class_id] = (code, class_option)

    schedules_data = load_json("class_schedules.json")
    schedules_by_class: dict[str, list[dict[str, Any]]] = {}
    for schedule in schedules_data.get("schedules", []):
        if (
            schedule.get("academic_year") == target_academic_year
            and schedule.get("term") == target_term
            and schedule.get("class_id")
        ):
            schedules_by_class.setdefault(schedule["class_id"], []).append(
                {
                    "day": schedule.get("day"),
                    "start_time": schedule.get("start_time"),
                    "end_time": schedule.get("end_time"),
                }
            )

    announcements_data = load_json("academic_announcements.json")
    cancelled_classes = {
        announcement.get("class_id")
        for announcement in announcements_data.get("announcements", [])
        if announcement.get("type") in {"class_cancellation", "class_cancelled"}
        and announcement.get("applied") is True
        and announcement.get("academic_year") == target_academic_year
        and announcement.get("term") == target_term
        and announcement.get("class_id")
    }

    occupied_slots: list[tuple[str, str, dict[str, Any]]] = []
    for course in courses:
        code = course.get("course_code", "")
        class_id = course.get("class_id", "")
        offered_entry = offering_by_class.get(class_id)
        if code not in offered_courses or offered_entry is None:
            _append_violation(
                violations,
                "not_offered",
                f"Mata kuliah/kelas {code} ({class_id}) tidak ditawarkan pada {target_academic_year} {target_term}.",
                [code] if code else [],
                [class_id] if class_id else [],
            )
            continue
        if offered_entry[0] != code:
            _append_violation(
                violations,
                "not_offered",
                f"Kelas {class_id} bukan penawaran untuk mata kuliah {code}.",
                [code],
                [class_id],
            )
        if offered_entry[1].get("status", "open") != "open":
            _append_violation(
                violations,
                "not_offered",
                f"Kelas {class_id} tidak berstatus open.",
                [code],
                [class_id],
            )
        if class_id in cancelled_classes:
            _append_violation(
                violations,
                "not_offered",
                f"Kelas {class_id} dibatalkan berdasarkan pengumuman yang diterapkan.",
                [code],
                [class_id],
            )

        capacity = offered_entry[1].get("capacity")
        enrolled = offered_entry[1].get("enrolled")
        if isinstance(capacity, int) and isinstance(enrolled, int) and capacity > 0:
            if enrolled >= capacity:
                _append_violation(
                    violations,
                    "quota_full",
                    f"Kuota kelas {class_id} penuh ({enrolled}/{capacity}).",
                    [code],
                    [class_id],
                )
        else:
            _append_violation(
                violations,
                "data_missing",
                f"Informasi kuota kelas {class_id} tidak lengkap.",
                [code],
                [class_id],
            )

        slots = schedules_by_class.get(class_id)
        if not slots:
            _append_violation(
                violations,
                "data_missing",
                f"Jadwal kelas {class_id} tidak tersedia untuk semester target.",
                [code],
                [class_id],
            )
            continue
        for slot in slots:
            for previous_code, previous_class, previous_slot in occupied_slots:
                if schedules_conflict(slot, previous_slot):
                    _append_violation(
                        violations,
                        "schedule_conflict",
                        f"Jadwal {code} bentrok dengan {previous_code}.",
                        [previous_code, code],
                        [previous_class, class_id],
                    )
            occupied_slots.append((code, class_id, slot))

    return {
        "plan_id": plan.get("plan_id", ""),
        "is_valid": not violations,
        "violations": violations,
        "total_sks_checked": total_sks,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
