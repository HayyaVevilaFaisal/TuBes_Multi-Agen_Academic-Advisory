import json
import shutil
from pathlib import Path
from unittest.mock import patch

from agents.course_analysis_agent import analyze_courses
from agents.orchestrator_agent import _what_if_future_impact
from agents.planning_agent import generate_study_plan
from agents.profile_agent import analyze_profile
from tools.academic_data import use_data_dir
from tools.planning_tools import (
    build_graduation_projection,
    build_semester_plan_alternatives,
)


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
TARGET_YEAR = "2026/2027"
TARGET_TERM = "ganjil"


def _read_preferences(data_dir: Path, student_id: str) -> dict:
    data = json.loads(
        (data_dir / "student_preferences.json").read_text(encoding="utf-8")
    )
    return next(
        preference
        for preference in data["preferences"]
        if preference["student_id"] == student_id
    )


def _profile(student_id: str, year: str, term: str) -> dict:
    result = analyze_profile(
        {
            "student_id": student_id,
            "target_academic_year": year,
            "target_term": term,
        }
    )
    assert result["status"] == "success", result["message"]
    return result["data"]


def _course_analysis(profile: dict, year: str, term: str) -> dict:
    result = analyze_courses(
        {
            "profile": profile,
            "target_academic_year": year,
            "target_term": term,
        }
    )
    assert result["status"] == "success", result["message"]
    return result["data"]


def _plan(profile: dict, preferences: dict, course_data: dict, year: str, term: str):
    plans, _ = build_semester_plan_alternatives(
        profile, course_data, preferences, year, term
    )
    return plans


def test_regular_semester_profile_can_reach_21_credits():
    with use_data_dir(DATA_DIR):
        profile = _profile("M003", TARGET_YEAR, TARGET_TERM)
        preferences = _read_preferences(DATA_DIR, "M003")
        course_data = _course_analysis(profile, TARGET_YEAR, TARGET_TERM)
        plans = _plan(profile, preferences, course_data, TARGET_YEAR, TARGET_TERM)

    assert set(profile["passed_courses"]) == {"IF101", "IF102", "IF103", "IF104"}
    assert plans[0]["total_sks"] == 21
    assert len(plans[0]["courses"]) == 7


def test_failed_courses_are_prioritized_and_block_dependent_course():
    with use_data_dir(DATA_DIR):
        profile = _profile("M002", TARGET_YEAR, "genap")
        preferences = _read_preferences(DATA_DIR, "M002")
        course_data = _course_analysis(profile, TARGET_YEAR, "genap")
        plans = _plan(profile, preferences, course_data, TARGET_YEAR, "genap")

    eligible_codes = {
        course["course_code"] for course in course_data["eligible_courses"]
    }
    ineligible = {
        course["course_code"]: course["reason_code"]
        for course in course_data["ineligible_courses"]
    }
    selected_codes = {course["course_code"] for course in plans[0]["courses"]}
    assert {"IF103", "IF201", "IF202"}.issubset(eligible_codes)
    assert ineligible["IF104"] == "prerequisite_missing"
    assert {"IF103", "IF201", "IF202"}.issubset(selected_codes)


def test_graduation_target_reports_capacity_without_claiming_feasibility():
    with use_data_dir(DATA_DIR):
        profile = _profile("M004", TARGET_YEAR, "genap")
        preferences = _read_preferences(DATA_DIR, "M004")
        projection, _ = build_graduation_projection(profile, preferences)

    assert projection["target_semester"] == 8
    assert projection["feasible"] is None
    assert any(
        "24 SKS tersisa" in risk and "kapasitas maksimum sampai target 63 SKS" in risk
        for risk in projection["risks"]
    )


def test_schedule_preference_uses_alternative_class_outside_blocked_time():
    with use_data_dir(DATA_DIR):
        profile = _profile("M005", TARGET_YEAR, TARGET_TERM)
        preferences = _read_preferences(DATA_DIR, "M005")
        course_data = _course_analysis(profile, TARGET_YEAR, TARGET_TERM)
        plans = _plan(profile, preferences, course_data, TARGET_YEAR, TARGET_TERM)

    selected = {course["course_code"]: course for course in plans[0]["courses"]}
    assert selected["IF202"]["class_id"] == "IF202-G-B"
    eligible = {
        course["course_code"]: course
        for course in course_data["eligible_courses"]
    }
    blocked = preferences["unavailable_times"][0]
    chosen_slots = next(
        option["schedule"]
        for option in eligible["IF202"]["available_classes"]
        if option["class_id"] == selected["IF202"]["class_id"]
    )
    assert not any(
        slot["day"] == blocked["day"]
        and slot["start_time"] < blocked["end_time"]
        and blocked["start_time"] < slot["end_time"]
        for slot in chosen_slots
    )


def test_announcement_class_full_refreshes_plan_to_alternative_section(tmp_path):
    data_dir = tmp_path / "data"
    shutil.copytree(DATA_DIR, data_dir)

    with use_data_dir(data_dir):
        profile = _profile("M003", TARGET_YEAR, TARGET_TERM)
        preferences = _read_preferences(data_dir, "M003")
        initial_courses = _course_analysis(profile, TARGET_YEAR, TARGET_TERM)
        initial_plan = _plan(
            profile, preferences, initial_courses, TARGET_YEAR, TARGET_TERM
        )[0]
        initial_if201 = next(
            course for course in initial_plan["courses"]
            if course["course_code"] == "IF201"
        )
        assert initial_if201["class_id"] == "IF201-G-A"

        announcement_path = data_dir / "academic_announcements.json"
        announcement_data = json.loads(announcement_path.read_text(encoding="utf-8"))
        announcement = next(
            item
            for item in announcement_data["announcements"]
            if item["announcement_id"] == "ANN003"
        )
        announcement["applied"] = True
        announcement["status"] = "active"
        announcement_path.write_text(
            json.dumps(announcement_data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        refreshed_courses = _course_analysis(profile, TARGET_YEAR, TARGET_TERM)
        refreshed_plan = _plan(
            profile, preferences, refreshed_courses, TARGET_YEAR, TARGET_TERM
        )[0]

    refreshed_if201 = next(
        course for course in refreshed_plan["courses"]
        if course["course_code"] == "IF201"
    )
    assert refreshed_if201["class_id"] == "IF201-G-B"


def test_conflicting_course_and_day_preferences_offer_a_relaxed_alternative():
    with use_data_dir(DATA_DIR):
        profile = _profile("M006", TARGET_YEAR, TARGET_TERM)
        preferences = _read_preferences(DATA_DIR, "M006")
        course_data = _course_analysis(profile, TARGET_YEAR, TARGET_TERM)
        plans = _plan(profile, preferences, course_data, TARGET_YEAR, TARGET_TERM)

    strict_plan = plans[0]
    strict_codes = {course["course_code"] for course in strict_plan["courses"]}
    assert strict_plan["total_sks"] < preferences["preferred_credits"]
    assert "IF208" not in strict_codes
    assert any("IF208" in tradeoff for tradeoff in strict_plan["tradeoffs"])

    flexible_plan = plans[-1]
    flexible_codes = {course["course_code"] for course in flexible_plan["courses"]}
    assert {"IF201", "IF202", "IF208"}.issubset(flexible_codes)
    assert flexible_plan["total_sks"] == 21
    assert any("melonggarkan batas 2 hari" in item for item in flexible_plan["tradeoffs"])


def test_planning_agent_preserves_constraint_tradeoffs():
    with use_data_dir(DATA_DIR):
        profile = _profile("M006", TARGET_YEAR, TARGET_TERM)
        preferences = _read_preferences(DATA_DIR, "M006")
        course_data = _course_analysis(profile, TARGET_YEAR, TARGET_TERM)
    payload = {
        "profile": profile,
        "preferences": preferences,
        "course_analysis": course_data,
        "planning_mode": "semester",
    }

    def rank_candidates(prompt: str) -> str:
        candidate_plans = json.loads(prompt)["candidate_plans"]
        return json.dumps(
            {"ranked_plan_ids": [plan["plan_id"] for plan in candidate_plans]}
        )

    with patch("agents.planning_agent._call_planning_llm", side_effect=rank_candidates):
        result = generate_study_plan(payload)

    assert result["status"] == "success"
    plans = result["data"]["semester_plans"]
    assert any(
        any("IF208" in tradeoff for tradeoff in plan["tradeoffs"])
        for plan in plans
    )
    assert any(
        any("melonggarkan batas 2 hari" in tradeoff for tradeoff in plan["tradeoffs"])
        for plan in plans
    )


def test_delaying_if103_identifies_future_required_dependent_if104():
    names = {
        "IF103": "Struktur Data",
        "IF104": "Algoritma Lanjut (Simulasi)",
    }
    impact = _what_if_future_impact(
        DATA_DIR,
        "K2024",
        ["IF103"],
        "2026/2027",
        "genap",
        names,
    )

    assert any("Pengulangan IF103 - Struktur Data" in line for line in impact)
    assert any(
        "IF104 - Algoritma Lanjut (Simulasi)" in line
        and "mata kuliah wajib" in line
        and "2027/2028 genap" in line
        for line in impact
    )
