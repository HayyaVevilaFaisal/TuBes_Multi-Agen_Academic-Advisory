import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.course_analysis_agent import analyze_courses
from agents.orchestrator_agent import AcademicOrchestrator, _compose_response
from agents.profile_agent import analyze_profile
from main import _run_demo_validation_scenario
from tools.planning_tools import build_semester_plan_alternatives, schedules_conflict


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
TARGET_YEAR = "2026/2027"
TARGET_TERM = "genap"


def _profile(student_id):
    result = analyze_profile(
        {
            "student_id": student_id,
            "target_academic_year": TARGET_YEAR,
            "target_term": TARGET_TERM,
        }
    )
    if result["status"] != "success" or result["data"] is None:
        raise AssertionError(result["message"])
    return result["data"]


def _simple_advisor(payload):
    return {
        "status": "success",
        "agent": "advisor_agent",
        "data": {
            "analysis_type": payload["analysis_type"],
            "recommendation": "Saran simulasi berdasarkan data yang tersedia.",
            "reasons": [],
            "risks": [],
            "suggested_course_codes": [],
            "next_steps": [],
            "assumptions": [],
        },
        "message": None,
        "sources": [],
    }


class DemoScenarioTests(unittest.TestCase):
    def test_recovery_profile_has_multiple_retakes_and_lower_credit_limit(self):
        profile = _profile("M002")

        self.assertEqual(profile["max_sks"], 15)
        self.assertEqual(set(profile["failed_courses"]), {"IF103", "IF201", "IF202"})

    def test_course_options_show_prerequisite_full_and_cancelled_cases(self):
        profile = _profile("M001")
        result = analyze_courses(
            {
                "profile": profile,
                "target_academic_year": TARGET_YEAR,
                "target_term": TARGET_TERM,
            }
        )
        self.assertEqual(result["status"], "success")
        course_data = result["data"]
        self.assertIsNotNone(course_data)
        ineligible = {
            course["course_code"]: course["reason_code"]
            for course in course_data["ineligible_courses"]
        }

        self.assertEqual(ineligible["IF104"], "prerequisite_missing")
        self.assertEqual(ineligible["IF204"], "quota_full")
        self.assertEqual(ineligible["IF205"], "not_offered")
        response = _compose_response(
            "course_options", profile, course_data, None, []
        )
        self.assertIn("IF204: Semua kelas IF204 sudah penuh", response)
        self.assertIn("IF205:", response)

    def test_planner_selects_nonconflicting_alternative_class(self):
        profile = _profile("M001")
        course_result = analyze_courses(
            {
                "profile": profile,
                "target_academic_year": TARGET_YEAR,
                "target_term": TARGET_TERM,
            }
        )
        self.assertEqual(course_result["status"], "success")
        preferences_data = json.loads(
            (DATA_DIR / "student_preferences.json").read_text(encoding="utf-8")
        )
        preferences = next(
            item
            for item in preferences_data["preferences"]
            if item["student_id"] == "M001"
        )

        plans, _ = build_semester_plan_alternatives(
            profile,
            course_result["data"],
            preferences,
            TARGET_YEAR,
            TARGET_TERM,
        )
        plan = plans[0]
        selected = {course["course_code"]: course for course in plan["courses"]}

        self.assertIn("IF206", selected)
        self.assertEqual(selected["IF207"]["class_id"], "IF207-B")
        schedules_data = json.loads(
            (DATA_DIR / "class_schedules.json").read_text(encoding="utf-8")
        )
        schedules_by_class = {}
        for schedule in schedules_data["schedules"]:
            schedules_by_class.setdefault(schedule["class_id"], []).append(schedule)
        self.assertFalse(
            schedules_conflict(
                schedules_by_class["IF206-A"][0],
                schedules_by_class[selected["IF207"]["class_id"]][0],
            )
        )

    def test_validation_fixtures_exercise_expected_violation_types(self):
        scenarios_data = json.loads(
            (DATA_DIR / "demo_validation_scenarios.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            {scenario["scenario_id"] for scenario in scenarios_data["scenarios"]},
            {
                "prerequisite-missing",
                "schedule-conflict",
                "class-full",
                "class-cancelled",
            },
        )
        for scenario in scenarios_data["scenarios"]:
            with self.subTest(scenario=scenario["scenario_id"]):
                _, validation = _run_demo_validation_scenario(
                    scenario["scenario_id"], TARGET_YEAR, TARGET_TERM
                )
                violation_codes = {
                    violation["code"] for violation in validation["violations"]
                }
                self.assertIn(scenario["expected_violation"], violation_codes)

    def test_what_if_can_use_unverified_demo_baseline_without_claiming_validation(self):
        planning_calls = 0

        def rank_candidates(prompt):
            nonlocal planning_calls
            planning_calls += 1
            candidate_plans = json.loads(prompt)["candidate_plans"]
            plan_ids = [plan["plan_id"] for plan in candidate_plans]
            return json.dumps({"ranked_plan_ids": plan_ids})

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            with patch(
                "agents.planning_agent._call_planning_llm",
                side_effect=rank_candidates,
            ):
                orchestrator = AcademicOrchestrator(
                    advisor_agent=_simple_advisor,
                    memory_dir=temp_path / "memory",
                    log_path=temp_path / "logs" / "agent_activity.jsonl",
                )
                result = orchestrator.handle_message(
                    {
                        "student_id": "M001",
                        "session_id": "what-if-demo",
                        "user_message": "Bagaimana jika IF201 ditunda?",
                        "target_academic_year": TARGET_YEAR,
                        "target_term": TARGET_TERM,
                    }
                )

        self.assertEqual(result["status"], "success")
        self.assertIn("Rencana simulasi", result["data"]["response"])
        self.assertIn("baseline simulasi", result["data"]["response"])
        self.assertIn(
            "- Status: belum dapat diverifikasi secara resmi",
            result["data"]["response"],
        )
        self.assertIn("belum berstatus resmi", result["data"]["response"])
        self.assertIn("Dampak ke prasyarat", result["data"]["response"])
        self.assertEqual(planning_calls, 1)


if __name__ == "__main__":
    unittest.main()
