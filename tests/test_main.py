import unittest

from agents.orchestrator_agent import _classify_intent
from main import MENU_ACTIONS, SCENARIO_COMMANDS, _parse_cli_input


class CliRoutingTests(unittest.TestCase):
    def test_scenario_shortcuts_reach_the_expected_orchestrator_routes(self):
        expected_intents = {
            "/profile": "profile",
            "/courses": "course_options",
            "/plan": "study_plan",
            "/graduation": "graduation_plan",
            "/career": "career",
            "/recovery": "recovery",
            "/refresh": "refresh_plan",
            "/credit-check": "credit_check",
        }

        self.assertEqual(set(SCENARIO_COMMANDS), set(expected_intents))
        for command, expected_intent in expected_intents.items():
            with self.subTest(command=command):
                message, action = _parse_cli_input(command)
                self.assertIsNone(action)
                self.assertEqual(_classify_intent(message), expected_intent)

    def test_numbered_menu_routes_to_the_expected_orchestrator_intents(self):
        expected_intents = {
            "1": "profile",
            "2": "course_options",
            "3": "study_plan",
            "4": "graduation_plan",
            "5": "career",
            "6": "recovery",
            "7": "what_if",
            "8": "credit_check",
            "9": "refresh_plan",
        }

        self.assertEqual(set(MENU_ACTIONS), set(expected_intents))
        for number, expected_intent in expected_intents.items():
            with self.subTest(number=number):
                self.assertEqual(
                    _classify_intent(MENU_ACTIONS[number]), expected_intent
                )

    def test_what_if_shortcut_routes_course_and_change(self):
        message, action = _parse_cli_input("/what-if IF201 ditunda")

        self.assertIsNone(action)
        self.assertEqual(_classify_intent(message), "what_if")
        self.assertIn("IF201", message)
        self.assertIn("ditunda", message)

    def test_what_if_without_details_routes_to_clarification(self):
        message, action = _parse_cli_input("/what-if")

        self.assertIsNone(action)
        self.assertEqual(_classify_intent(message), "what_if")

    def test_free_form_message_is_preserved(self):
        self.assertEqual(
            _parse_cli_input("  Saya ingin melihat kondisi akademik saya  "),
            ("Saya ingin melihat kondisi akademik saya", None),
        )

    def test_information_commands_do_not_call_agents(self):
        self.assertEqual(_parse_cli_input("/help"), (None, "help"))
        self.assertEqual(_parse_cli_input("/examples"), (None, "examples"))

    def test_unknown_slash_command_is_not_sent_to_intent_classifier(self):
        self.assertEqual(_parse_cli_input("/not-a-command"), (None, "unknown"))
