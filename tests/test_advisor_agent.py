import json
import sys
from types import ModuleType
from unittest.mock import patch

from agents.advisor_agent import _parse_advice, provide_advice
from stubs.agent_stubs import load_mock


def test_advisor_uses_configured_model_and_career_data():
    captured = {}
    response = {
        "analysis_type": "career",
        "recommendation": "Pertimbangkan jalur AI Engineer.",
        "reasons": ["Sesuai minat yang tercatat."],
        "risks": [],
        "suggested_course_codes": ["IF301"],
        "next_steps": [],
        "assumptions": [],
    }

    class FakeAgent:
        def __init__(self, *, model, system_prompt, callback_handler):
            captured["model"] = model
            captured["system_prompt"] = system_prompt
            captured["callback_handler"] = callback_handler

        def __call__(self, prompt):
            captured["prompt"] = prompt
            return json.dumps(response)

    strands_module = ModuleType("strands")
    strands_module.Agent = FakeAgent
    config_module = ModuleType("config")
    config_module.get_model = lambda: "test-model"

    payload = {
        "student_id": "M001",
        "question": "Rekomendasi karier untuk saya",
        "analysis_type": "career",
        "profile": load_mock("profile_result.json")["data"],
        "preferences": {
            "preferred_credits": 21,
            "graduation_target_semester": 8,
            "interests": ["Artificial Intelligence"],
            "career_goal": "AI Engineer",
            "unavailable_times": [],
            "preferred_days": ["senin"],
            "strict_schedule": False,
        },
        "validated_plans": [],
        "graduation_plan": None,
        "what_if_change": None,
    }

    with patch.dict(
        sys.modules, {"strands": strands_module, "config": config_module}
    ):
        result = provide_advice(payload)

    assert captured["model"] == "test-model"
    assert captured["callback_handler"] is None
    assert "career_paths" in captured["prompt"]
    assert "AI Engineer" in captured["prompt"]
    assert "graduation_credit_progress" in captured["prompt"]
    assert "Jangan menyatakan mata kuliah rekomendasi memenuhi SKS wajib/pilihan" in captured["system_prompt"]
    assert result["data"]["suggested_course_codes"] == ["IF301"]
    assert result["sources"] == ["student_preferences.json", "career_mapping.json"]


def test_advisor_reports_invalid_recommendation_type():
    response = {
        "analysis_type": "what_if",
        "recommendation": {"text": "Tunda IF201."},
        "reasons": [],
        "risks": [],
        "suggested_course_codes": [],
        "next_steps": [],
        "assumptions": [],
    }

    try:
        _parse_advice(json.dumps(response), "what_if")
    except ValueError as error:
        assert "dict" in str(error)
    else:
        raise AssertionError("Expected malformed recommendation output to fail.")
