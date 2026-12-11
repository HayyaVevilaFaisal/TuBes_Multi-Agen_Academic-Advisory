from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from agents.planning_agent import generate_study_plan
from agents.validation_agent import validate_study_plan
from schemas import PlanningInput, ValidationInput


def _mock_planning_llm(prompt):
    context_prompt = prompt.partition("\n\nKoreksi respons sebelumnya")[0]
    candidates = json.loads(context_prompt)["candidate_plans"]
    plan_ids = [candidate["plan_id"] for candidate in candidates]
    return json.dumps({"ranked_plan_ids": plan_ids})


class TestPlanningAndValidation(unittest.TestCase):
    def setUp(self):
        planning_llm_patch = patch(
            "agents.planning_agent._call_planning_llm",
            side_effect=_mock_planning_llm,
        )
        planning_llm_patch.start()
        self.addCleanup(planning_llm_patch.stop)

        self.profile = {
            "student_id": "M001",
            "current_semester": 5,
            "curriculum_id": "K2024",
            "gpa": 3.4,
            "latest_ips": 3.3,
            "total_credits_passed": 60,
            "max_sks": 21,
            "passed_courses": ["IF101"],
            "failed_courses": ["IF103"],
            "incomplete_required_courses": ["IF103", "IF201", "IF202"],
            "graduation_requirements_remaining": ["SKS wajib belum terpenuhi"],
        }
        self.preferences = {
            "preferred_credits": 21,
            "graduation_target_semester": 8,
            "interests": ["Artificial Intelligence"],
            "career_goal": "AI Engineer",
            "unavailable_times": [
                {
                    "day": "jumat",
                    "start_time": "08:00",
                    "end_time": "12:00",
                }
            ],
            "preferred_days": ["senin", "selasa"],
            "strict_schedule": True,
        }
        self.course_analysis = {
            "student_id": "M001",
            "eligible_courses": [
                {
                    "course_code": "IF201",
                    "credits": 3,
                    "priority": "high",
                    "reason": "Prasyarat terpenuhi",
                    "available_classes": [
                        {
                            "class_id": "IF201-A",
                            "available_seats": 5,
                            "schedule": [
                                {
                                    "day": "senin",
                                    "start_time": "08:00",
                                    "end_time": "09:40",
                                }
                            ],
                        }
                    ],
                },
                {
                    "course_code": "IF202",
                    "credits": 3,
                    "priority": "medium",
                    "reason": "Tidak memiliki prasyarat",
                    "available_classes": [
                        {
                            "class_id": "IF202-A",
                            "available_seats": 10,
                            "schedule": [
                                {
                                    "day": "selasa",
                                    "start_time": "10:00",
                                    "end_time": "11:40",
                                }
                            ],
                        }
                    ],
                },
            ],
            "ineligible_courses": [],
            "data_as_of": "2026-12-02",
        }
        self.planning_input: PlanningInput = {
            "profile": self.profile,
            "course_analysis": self.course_analysis,
            "preferences": self.preferences,
            "planning_mode": "semester",
        }
        self.validation_input: ValidationInput = {
            "student_id": "M001",
            "profile": self.profile,
            "plan": {
                "plan_id": "PLAN-M001-1",
                "academic_year": "2026/2027",
                "term": "genap",
                "total_sks": 6,
                "courses": [
                    {"course_code": "IF201", "class_id": "IF201-A", "credits": 3},
                    {"course_code": "IF202", "class_id": "IF202-A", "credits": 3},
                ],
                "rationale": "Rencana test",
                "tradeoffs": [],
            },
            "target_academic_year": "2026/2027",
            "target_term": "genap",
        }

    def test_planning_output_matches_schema_and_uses_preferences(self):
        result = generate_study_plan(self.planning_input)

        self.assertEqual(result["status"], "success")
        self.assertEqual(
            set(result),
            {"status", "agent", "data", "message", "sources"},
        )
        data = result["data"]
        self.assertIsNotNone(data)
        self.assertEqual(
            set(data),
            {"student_id", "semester_plans", "graduation_plan", "assumptions"},
        )
        plan = data["semester_plans"][0]
        self.assertEqual(plan["academic_year"], "2026/2027")
        self.assertEqual(plan["term"], "genap")
        self.assertEqual(plan["total_sks"], 6)
        self.assertEqual(
            set(plan["courses"][0]),
            {"course_code", "class_id", "credits"},
        )
        self.assertEqual(data["graduation_plan"], None)

    def test_planning_llm_ranks_candidates_and_python_grounds_explanations(self):
        captured = {}

        def rank_candidates(prompt):
            context = json.loads(prompt)
            candidates = context["candidate_plans"]
            captured["candidates"] = candidates
            plan_ids = [candidate["plan_id"] for candidate in candidates]
            ranked_ids = list(reversed(plan_ids))
            return json.dumps({"ranked_plan_ids": ranked_ids})

        with patch(
            "agents.planning_agent._call_planning_llm",
            side_effect=rank_candidates,
        ):
            result = generate_study_plan(self.planning_input)

        plans = result["data"]["semester_plans"]
        expected_by_id = {
            candidate["plan_id"]: candidate for candidate in captured["candidates"]
        }
        self.assertEqual(
            [plan["plan_id"] for plan in plans],
            list(reversed(list(expected_by_id))),
        )
        for plan in plans:
            candidate = expected_by_id[plan["plan_id"]]
            self.assertEqual(plan["total_sks"], candidate["total_sks"])
            self.assertEqual(
                [
                    (course["course_code"], course["class_id"], course["credits"])
                    for course in plan["courses"]
                ],
                [
                    (course["course_code"], course["class_id"], course["credits"])
                    for course in candidate["courses"]
                ],
            )
            self.assertIn(f"{plan['total_sks']} SKS", plan["rationale"])
            self.assertIn("Target beban yang dimasukkan 21 SKS", plan["rationale"])
            self.assertEqual(
                plan["tradeoffs"],
                [f"Beban rencana {21 - plan['total_sks']} SKS di bawah target."],
            )
            self.assertNotIn("hari pilihan", plan["rationale"])
            self.assertNotIn("minat", plan["rationale"])

    def test_planning_retries_when_llm_omits_a_candidate(self):
        response_count = 0

        def partial_reply(prompt):
            nonlocal response_count
            response_count += 1
            if response_count > 1:
                return _mock_planning_llm(
                    prompt.partition("\n\nKoreksi respons sebelumnya")[0]
                )
            candidate = json.loads(prompt)["candidate_plans"][0]
            return json.dumps({"ranked_plan_ids": [candidate["plan_id"]]})

        with patch(
            "agents.planning_agent._call_planning_llm",
            side_effect=partial_reply,
        ) as planning_llm:
            result = generate_study_plan(self.planning_input)

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(result["data"]["semester_plans"]), 2)
        self.assertEqual(planning_llm.call_count, 2)

    def test_graduation_plan_does_not_claim_feasibility(self):
        payload = dict(self.planning_input)
        payload["planning_mode"] = "graduation"

        result = generate_study_plan(payload)

        self.assertEqual(result["status"], "success")
        graduation_plan = result["data"]["graduation_plan"]
        self.assertIsNone(graduation_plan["feasible"])
        self.assertIsNone(graduation_plan["estimated_graduation_semester"])
        self.assertTrue(graduation_plan["risks"])
        self.assertEqual(
            set(graduation_plan),
            {
                "target_semester",
                "estimated_graduation_semester",
                "feasible",
                "semesters",
                "risks",
                "assumptions",
            },
        )

    def test_planning_requests_clarification_when_target_period_is_ambiguous(self):
        payload = dict(self.planning_input)
        payload["course_analysis"] = {
            **self.course_analysis,
            "eligible_courses": [],
        }

        result = generate_study_plan(payload)

        self.assertEqual(result["status"], "needs_clarification")
        self.assertIsNone(result["data"])
        self.assertTrue(result["message"])

    def test_revision_feedback_selects_an_alternative_class(self):
        payload = deepcopy(self.planning_input)
        payload["course_analysis"]["eligible_courses"][0][
            "available_classes"
        ].append(
            {
                "class_id": "IF201-B",
                "available_seats": 2,
                "schedule": [
                    {
                        "day": "senin",
                        "start_time": "10:00",
                        "end_time": "11:00",
                    }
                ],
            }
        )
        payload["revision_feedback"] = [
            {
                "code": "quota_full",
                "message": "Kelas IF201-A penuh.",
                "course_codes": ["IF201"],
                "class_ids": ["IF201-A"],
            }
        ]

        result = generate_study_plan(payload)

        planned_courses = result["data"]["semester_plans"][0]["courses"]
        planned_if201 = next(
            course for course in planned_courses if course["course_code"] == "IF201"
        )
        self.assertEqual(planned_if201["class_id"], "IF201-B")

    def _validation_data(
        self, *, overlapping=False, cancelled=False, full=False, max_credits=21
    ):
        schedule_b = {
            "schedule_id": "SCH002",
            "class_id": "IF202-A",
            "academic_year": "2026/2027",
            "term": "genap",
            "day": "senin" if overlapping else "selasa",
            "start_time": "09:00" if overlapping else "10:00",
            "end_time": "11:00" if overlapping else "11:40",
        }
        return {
            "academic_rules.json": {
                "academic_rules": [
                    {
                        "curriculum_id": "K2024",
                        "is_official": True,
                        "credit_limits": [
                            {
                                "min_ips": 3.0,
                                "max_ips_inclusive": 4.0,
                                "max_credits": max_credits,
                            }
                        ],
                    }
                ]
            },
            "curriculum.json": {
                "curricula": [
                    {
                        "curriculum_id": "K2024",
                        "catalog_scope": "complete",
                        "courses": [
                            {
                                "course_code": "IF201",
                                "prerequisites": [{"any_of": ["IF101", "IF102"]}],
                            },
                            {"course_code": "IF202", "prerequisites": []},
                        ],
                    }
                ]
            },
            "course_offerings.json": {
                "offerings": [
                    {
                        "academic_year": "2026/2027",
                        "term": "genap",
                        "course_code": "IF201",
                        "classes": [
                            {
                                "class_id": "IF201-A",
                                "capacity": 40,
                                "enrolled": 40 if full else 20,
                                "status": "open",
                            }
                        ],
                    },
                    {
                        "academic_year": "2026/2027",
                        "term": "genap",
                        "course_code": "IF202",
                        "classes": [
                            {
                                "class_id": "IF202-A",
                                "capacity": 40,
                                "enrolled": 20,
                                "status": "open",
                            }
                        ],
                    },
                ]
            },
            "class_schedules.json": {
                "schedules": [
                    {
                        "schedule_id": "SCH001",
                        "class_id": "IF201-A",
                        "academic_year": "2026/2027",
                        "term": "genap",
                        "day": "senin",
                        "start_time": "08:00",
                        "end_time": "09:40",
                    },
                    schedule_b,
                ]
            },
            "academic_announcements.json": {
                "announcements": [
                    {
                        "type": "class_cancellation",
                        "class_id": "IF201-A",
                        "academic_year": "2026/2027",
                        "term": "genap",
                        "applied": cancelled,
                    }
                ]
            },
        }

    def _validate_with_data(self, data, payload=None):
        files = self._validation_data() if data is None else data
        with patch(
            "tools.validation_tools.load_json",
            side_effect=lambda filename: files[filename],
        ):
            return validate_study_plan(payload or self.validation_input)

    def test_validation_accepts_any_of_prerequisite_and_matches_schema(self):
        result = self._validate_with_data(self._validation_data())

        self.assertEqual(result["status"], "success")
        self.assertTrue(result["data"]["is_valid"])
        self.assertEqual(result["data"]["violations"], [])
        self.assertEqual(result["data"]["total_sks_checked"], 6)
        self.assertEqual(
            set(result["data"]),
            {"plan_id", "is_valid", "violations", "total_sks_checked", "checked_at"},
        )

    def test_validation_reports_constraints_in_schema_shape(self):
        data = self._validation_data(
            overlapping=True, full=True, max_credits=4
        )
        payload = dict(self.validation_input)
        payload["profile"] = {**self.profile, "passed_courses": []}

        result = self._validate_with_data(data, payload)

        self.assertFalse(result["data"]["is_valid"])
        violations = result["data"]["violations"]
        codes = {violation["code"] for violation in violations}
        self.assertIn("sks_limit", codes)
        self.assertIn("prerequisite", codes)
        self.assertIn("schedule_conflict", codes)
        self.assertIn("quota_full", codes)
        for violation in violations:
            self.assertEqual(
                set(violation),
                {"code", "message", "course_codes", "class_ids"},
            )

    def test_validation_checks_only_applied_class_cancellations(self):
        result = self._validate_with_data(
            self._validation_data(cancelled=True)
        )

        self.assertFalse(result["data"]["is_valid"])
        cancellation = [
            item
            for item in result["data"]["violations"]
            if "dibatalkan" in item["message"]
        ]
        self.assertEqual(len(cancellation), 1)

    def test_unofficial_or_partial_data_cannot_validate_as_success(self):
        data = self._validation_data()
        data["academic_rules.json"]["academic_rules"][0]["is_official"] = False
        data["curriculum.json"]["curricula"][0]["catalog_scope"] = "partial_demo"

        result = self._validate_with_data(data)

        self.assertFalse(result["data"]["is_valid"])
        self.assertGreaterEqual(
            sum(v["code"] == "data_missing" for v in result["data"]["violations"]),
            2,
        )

    def test_validation_rejects_mismatched_target_period(self):
        payload = dict(self.validation_input)
        payload["target_term"] = "ganjil"

        result = validate_study_plan(payload)

        self.assertEqual(result["status"], "error")
        self.assertIsNone(result["data"])


if __name__ == "__main__":
    unittest.main()
