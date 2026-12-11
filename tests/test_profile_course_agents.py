import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from agents.course_analysis_agent import analyze_courses
from agents.profile_agent import analyze_profile
from agents import course_analysis_agent
from stubs.agent_stubs import analyze_courses as stub_analyze_courses
from stubs.agent_stubs import analyze_profile as stub_analyze_profile


ROOT = Path(__file__).resolve().parent.parent


def _mock_data(filename):
    with (ROOT / "mocks" / filename).open("r", encoding="utf-8") as file:
        return json.load(file)["data"]


def _profile_input(student_id="M001"):
    return {
        "student_id": student_id,
        "target_academic_year": "2026/2027",
        "target_term": "genap",
    }


class ProfileCourseAgentTests(TestCase):
    def test_profile_analysis_uses_simulated_student_record(self):
        actual = analyze_profile(_profile_input())
        stub = stub_analyze_profile(_profile_input())

        self.assertEqual(actual["status"], "success")
        self.assertEqual(actual["agent"], "profile_agent")
        self.assertEqual(actual["data"]["student_id"], "M001")
        self.assertEqual(actual["data"]["failed_courses"], ["IF103"])
        self.assertIn("IF104", actual["data"]["incomplete_required_courses"])
        self.assertEqual(stub["data"], _mock_data("profile_result.json"))


    def test_course_analysis_uses_added_demo_offerings(self):
        profile = analyze_profile(_profile_input())["data"]
        self.assertIsNotNone(profile)
        payload = {
            "profile": profile,
            "target_academic_year": "2026/2027",
            "target_term": "genap",
        }

        actual = analyze_courses(payload)
        stub = stub_analyze_courses(payload)
        expected = _mock_data("course_result.json")

        self.assertEqual(actual["status"], "success")
        self.assertEqual(actual["agent"], "course_analysis_agent")
        self.assertIsNotNone(actual["data"])
        self.assertEqual(actual["data"]["student_id"], "M001")
        eligible_codes = {
            course["course_code"] for course in actual["data"]["eligible_courses"]
        }
        self.assertTrue({"IF103", "IF201", "IF202", "IF206", "IF207"} <= eligible_codes)
        ineligible_codes = {
            course["course_code"]: course["reason_code"]
            for course in actual["data"]["ineligible_courses"]
        }
        self.assertEqual(ineligible_codes["IF104"], "prerequisite_missing")
        self.assertEqual(ineligible_codes["IF204"], "quota_full")
        self.assertEqual(ineligible_codes["IF205"], "not_offered")
        self.assertEqual(stub["data"], expected)


    def test_profile_unknown_student_is_not_reported_as_success(self):
        result = analyze_profile(_profile_input("M999"))

        self.assertEqual(result["status"], "error")
        self.assertIsNone(result["data"])
        self.assertIn("tidak ditemukan", result["message"])


    def test_course_analysis_marks_applied_class_cancellation_ineligible(self):
        original_read_records = course_analysis_agent.read_records

        def read_records_with_cancellation(filename, collection):
            rows = original_read_records(filename, collection)
            if filename == "academic_announcements.json":
                rows[0]["applied"] = True
            return rows

        profile = analyze_profile(_profile_input())["data"]
        self.assertIsNotNone(profile)
        with patch.object(
            course_analysis_agent,
            "read_records",
            side_effect=read_records_with_cancellation,
        ):
            result = analyze_courses(
                {
                    "profile": profile,
                    "target_academic_year": "2026/2027",
                    "target_term": "genap",
                }
            )

        self.assertEqual(result["status"], "success")
        self.assertIsNotNone(result["data"])
        self.assertNotIn(
            "IF201",
            {
                course["course_code"]
                for course in result["data"]["eligible_courses"]
            },
        )
        cancelled = next(
            course
            for course in result["data"]["ineligible_courses"]
            if course["course_code"] == "IF201"
        )
        self.assertEqual(cancelled["reason_code"], "not_offered")

    def test_course_analysis_reports_full_class_quota(self):
        original_read_records = course_analysis_agent.read_records

        def read_records_with_full_class(filename, collection):
            rows = original_read_records(filename, collection)
            if filename == "course_offerings.json":
                for offering in rows:
                    if offering["course_code"] == "IF201":
                        offered_class = offering["classes"][0]
                        offered_class["capacity"] = offered_class["enrolled"]
            return rows

        profile = analyze_profile(_profile_input())["data"]
        self.assertIsNotNone(profile)
        with patch.object(
            course_analysis_agent,
            "read_records",
            side_effect=read_records_with_full_class,
        ):
            result = analyze_courses(
                {
                    "profile": profile,
                    "target_academic_year": "2026/2027",
                    "target_term": "genap",
                }
            )

        self.assertEqual(result["status"], "success")
        self.assertIsNotNone(result["data"])
        full = next(
            course
            for course in result["data"]["ineligible_courses"]
            if course["course_code"] == "IF201"
        )
        self.assertEqual(full["reason_code"], "quota_full")
