import json
from pathlib import Path

import pytest

from agents.course_analysis_agent import analyze_courses
from agents.orchestrator_agent import (
    AcademicOrchestrator,
    _career_advice_response,
    _classify_intent_with_llm,
)
from agents.planning_agent import generate_study_plan
from agents.profile_agent import analyze_profile
from agents.validation_agent import validate_study_plan
from stubs.agent_stubs import (
    analyze_courses as stub_analyze_courses,
    analyze_profile as stub_analyze_profile,
    generate_study_plan as stub_generate_study_plan,
    provide_advice as stub_provide_advice,
    validate_study_plan as stub_validate_study_plan,
)


def _orchestrator(tmp_path, intent_classifier=lambda _message: None):
    return AcademicOrchestrator(
        profile_agent=stub_analyze_profile,
        course_agent=stub_analyze_courses,
        planning_agent=stub_generate_study_plan,
        validation_agent=stub_validate_study_plan,
        advisor_agent=stub_provide_advice,
        intent_classifier=intent_classifier,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )


def test_orchestrator_defaults_to_implemented_agents(tmp_path):
    orchestrator = AcademicOrchestrator(
        advisor_agent=stub_provide_advice,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )

    assert orchestrator.profile_agent is analyze_profile
    assert orchestrator.course_agent is analyze_courses
    assert orchestrator.planning_agent is generate_study_plan
    assert orchestrator.validation_agent is validate_study_plan
    assert orchestrator.intent_classifier is _classify_intent_with_llm


def test_default_agents_complete_study_plan_pipeline(tmp_path, monkeypatch):
    def planning_model_reply(prompt):
        candidates = json.loads(prompt)["candidate_plans"]
        plan_ids = [candidate["plan_id"] for candidate in candidates]
        return json.dumps({"ranked_plan_ids": plan_ids})

    monkeypatch.setattr(
        "agents.planning_agent._call_planning_llm",
        planning_model_reply,
    )
    orchestrator = AcademicOrchestrator(
        advisor_agent=_simple_advisor,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )

    result = orchestrator.handle_message(
        _payload("Tolong susun rencana studi semester ini")
    )

    assert result["status"] == "success"
    assert result["data"]["agents_used"] == [
        "orchestrator_agent",
        "profile_agent",
        "course_analysis_agent",
        "planning_agent",
        "validation_agent",
    ]
    assert all(
        trace["status"] == "success"
        for trace in result["data"]["traces"]
        if trace["agent"] != "orchestrator_agent"
    )
    assert "Ringkasan rencana" in result["data"]["response"]
    assert "Status validasi: belum dapat diverifikasi secara resmi" in result["data"]["response"]
    assert "Keterbatasan validasi:" in result["data"]["response"]


def _payload(message, session_id="test-session"):
    return {
        "student_id": "M001",
        "session_id": session_id,
        "user_message": message,
        "target_academic_year": "2026/2027",
        "target_term": "genap",
    }


def _simple_advisor(payload):
    return {
        "status": "success",
        "agent": "advisor_agent",
        "data": {
            "analysis_type": payload["analysis_type"],
            "recommendation": "Rekomendasi berdasarkan data yang tersedia.",
            "reasons": [],
            "risks": [],
            "suggested_course_codes": [],
            "next_steps": [],
            "assumptions": [],
        },
        "message": None,
        "sources": [],
    }


def test_routes_course_question_to_profile_and_course_analysis(tmp_path):
    result = _orchestrator(tmp_path).handle_message(_payload("Mata kuliah apa yang bisa saya ambil?"))

    assert result["status"] == "success"
    assert result["data"]["intent"] == "course_options"
    assert result["data"]["agents_used"] == [
        "orchestrator_agent",
        "profile_agent",
        "course_analysis_agent",
    ]
    assert "IF201 - Pemrograman Lanjut" in result["data"]["response"]
    assert "IF201" in result["data"]["response"]
    assert "course_offerings.json" in result["sources"]


def test_plan_workflow_validates_and_persists_result(tmp_path):
    orchestrator = _orchestrator(tmp_path)
    result = orchestrator.handle_message(_payload("Tolong susun rencana studi semester ini"))

    assert result["status"] == "success"
    assert result["data"]["intent"] == "study_plan"
    assert "- Status validasi: lulus." in result["data"]["response"]
    assert "IF201 - Pemrograman Lanjut" in result["data"]["response"]
    assert result["data"]["plan_ids"] == ["PLAN001"]
    memory_file = tmp_path / "memory" / "M001__test-session.json"
    saved = json.loads(memory_file.read_text(encoding="utf-8"))
    assert saved["validated_plans"][0]["plan_id"] == "PLAN001"


def test_graduation_request_runs_planning_validation_and_advisor(tmp_path):
    orchestrator = AcademicOrchestrator(
        profile_agent=stub_analyze_profile,
        course_agent=stub_analyze_courses,
        planning_agent=stub_generate_study_plan,
        validation_agent=stub_validate_study_plan,
        advisor_agent=_simple_advisor,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )
    result = orchestrator.handle_message(_payload("Buat rencana studi hingga lulus"))

    assert result["status"] == "success"
    assert result["data"]["intent"] == "graduation_plan"
    assert result["data"]["agents_used"] == [
        "orchestrator_agent",
        "profile_agent",
        "course_analysis_agent",
        "planning_agent",
        "validation_agent",
        "advisor_agent",
    ]


def test_what_if_uses_previous_plan_context_and_advisor_stub(tmp_path):
    orchestrator = _orchestrator(tmp_path)
    orchestrator.handle_message(_payload("Tolong susun rencana studi semester ini"))
    result = orchestrator.handle_message(
        _payload("Bagaimana jika IF201 ditunda?", session_id="test-session")
    )

    assert result["status"] == "success"
    assert result["data"]["intent"] == "what_if"
    assert "advisor_agent" not in result["data"]["agents_used"]
    assert "IF201" in result["data"]["response"]
    assert result["data"]["plan_ids"] == ["PLAN001"]


def test_what_if_delay_rebuilds_validates_and_shares_simulated_plan(tmp_path):
    def advisor(_payload):
        raise AssertionError("What-if responses must not use free-form AI advice.")

    orchestrator = AcademicOrchestrator(
        profile_agent=stub_analyze_profile,
        course_agent=stub_analyze_courses,
        planning_agent=stub_generate_study_plan,
        validation_agent=stub_validate_study_plan,
        advisor_agent=advisor,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )
    result = orchestrator.handle_message(
        _payload("Bagaimana jika IF201 ditunda?", session_id="delay-session")
    )

    assert result["status"] == "success"
    assert "Rencana awal\n- ID: PLAN001\n- Beban: 6 SKS" in result["data"]["response"]
    assert "Rencana simulasi\n- ID: PLAN001-WHATIF\n- Beban: 3 SKS" in result["data"]["response"]
    assert "IF202 - Analisis Data Dasar (3 SKS)" in result["data"]["response"]
    assert "- Status: lulus." in result["data"]["response"]
    assert "Fakta dari data\n- IF202 - Analisis Data Dasar: Tidak memiliki prasyarat" in result["data"]["response"]
    assert "18 SKS di bawah preferensi 21 SKS" in result["data"]["response"]
    assert "Saran tambahan Advisor AI" not in result["data"]["response"]
    assert "9 SKS" not in result["data"]["response"]
    assert any(
        trace["agent"] == "validation_agent"
        and "PLAN001-WHATIF valid" in trace["summary"]
        for trace in result["data"]["traces"]
    )
    saved = json.loads(
        (tmp_path / "memory" / "M001__delay-session.json").read_text(
            encoding="utf-8"
        )
    )
    assert saved["validated_plans"][0]["plan_id"] == "PLAN001"
    assert saved["last_what_if"]["plan"]["plan_id"] == "PLAN001-WHATIF"
    assert saved["last_what_if"]["plan"]["total_sks"] == 3
    assert [
        course["course_code"]
        for course in saved["last_what_if"]["plan"]["courses"]
    ] == ["IF202"]
    assert saved["last_what_if"]["validation"]["is_valid"] is True


def test_career_response_reports_credit_unknowns_and_labels_model_claims(tmp_path):
    captured = {}

    def advisor(payload):
        captured["advisor_payload"] = payload
        result = _simple_advisor(payload)
        result["data"]["recommendation"] = (
            "Jalur ini memenuhi semua kebutuhan SKS wajib dan pilihan."
        )
        return result

    def planning(payload):
        captured["planning_payload"] = payload
        from stubs.agent_stubs import generate_study_plan

        return generate_study_plan(payload)

    def validation(payload):
        captured["validation_payload"] = payload
        from stubs.agent_stubs import validate_study_plan

        return validate_study_plan(payload)

    orchestrator = AcademicOrchestrator(
        profile_agent=stub_analyze_profile,
        course_agent=stub_analyze_courses,
        advisor_agent=advisor,
        planning_agent=planning,
        validation_agent=validation,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )
    result = orchestrator.handle_message(
        _payload(
            "Untuk jalur karier AI Engineer, apakah IF301 dan IF302 memenuhi "
            "kebutuhan SKS wajib dan pilihan saya?",
            session_id="career-credit-check",
        )
    )

    response = result["data"]["response"]
    assert result["status"] == "success"
    assert result["data"]["intent"] == "credit_check"
    assert result["data"]["agents_used"] == [
        "orchestrator_agent",
        "profile_agent",
        "course_analysis_agent",
        "planning_agent",
        "validation_agent",
        "advisor_agent",
    ]
    assert response.startswith(
        "Ringkasan konsultasi karier\n\nJalur karier\n"
        "- Jalur karier: AI Engineer (CAR001)."
    )
    assert (
        "\n\nKeterampilan yang disarankan dari career_mapping\n"
        "- Python\n- Machine Learning\n- Data Analysis\n\n"
        "Kecocokan kompetensi\n"
        "- Sudah tercatat: Python, Data Analysis.\n"
        "- Perlu dikembangkan: Machine Learning.\n\n"
        "Mata kuliah rekomendasi\n"
        "- IF301 - Pengembangan Sistem Cerdas (3 SKS, jenis pilihan)\n"
        "- IF302 - Pembelajaran Mesin (3 SKS, jenis pilihan)"
    ) in response
    assert (
        "Pemetaan karier hanya memberi rekomendasi dan tidak menjamin mata "
        "kuliah ditawarkan pada semester target."
    ) in response
    assert "Jumlah SKS yang tercatat di katalog: 6 SKS pilihan." in response
    assert "sisa belum dapat dihitung" in response
    assert "Kesimpulan pemenuhan SKS wajib/pilihan belum dapat dipastikan" in response
    assert "Aturan SKS yang digunakan berstatus simulasi, bukan resmi." in response
    assert "Hasil validasi SKS: belum dapat diverifikasi secara resmi." in response
    assert "Narasi bebas Advisor AI tidak ditampilkan" in response
    assert "Jalur ini memenuhi semua kebutuhan SKS wajib dan pilihan." not in response
    assert captured["planning_payload"]["planning_mode"] == "graduation"
    assert captured["planning_payload"]["credit_check_target_courses"] == ["IF301", "IF302"]
    assert captured["validation_payload"]["credit_check_target_courses"] == [
        "IF301",
        "IF302",
    ]
    assert captured["advisor_payload"]["graduation_credit_validation"]["status"] == "unknown"
    assert "curriculum.json" in result["sources"]
    assert "academic_rules.json" in result["sources"]


def test_career_advisor_followups_are_grouped_as_bullets():
    response = _career_advice_response(
        Path(__file__).resolve().parents[1] / "data",
        {"curriculum_id": "K2024"},
        {"career_goal": "AI Engineer"},
        {
            "recommendation": "IF301 dan IF302 mendukung jalur AI Engineer.",
            "reasons": ["Keduanya tercantum di career_mapping."],
            "next_steps": ["Periksa penawaran semester ini."],
        },
        "Apa mata kuliah terkait karier AI Engineer?",
    )

    assert (
        "\n\nSaran tambahan Advisor AI (narasi model, belum diverifikasi)\n"
        "- IF301 dan IF302 mendukung jalur AI Engineer."
    ) in response
    assert "\n\nAlasan (narasi model)\n- Keduanya tercantum di career_mapping." in response
    assert "\n\nLangkah lanjutan (narasi model)\n- Periksa penawaran semester ini." in response


def test_invalid_plan_is_revised_at_most_three_times(tmp_path):
    planning_calls = 0

    def planning_agent(payload):
        nonlocal planning_calls
        planning_calls += 1
        from stubs.agent_stubs import generate_study_plan

        return generate_study_plan(payload)

    def invalid_validation(payload):
        return {
            "status": "success",
            "agent": "validation_agent",
            "data": {
                "plan_id": payload["plan"]["plan_id"],
                "is_valid": False,
                "violations": [
                    {
                        "code": "quota_full",
                        "message": "Kuota kelas penuh.",
                        "course_codes": ["IF201"],
                        "class_ids": ["IF201-A"],
                    }
                ],
                "total_sks_checked": payload["plan"]["total_sks"],
                "checked_at": "2026-12-07T00:00:00+07:00",
            },
            "message": None,
            "sources": ["course_offerings.json"],
        }

    orchestrator = AcademicOrchestrator(
        profile_agent=stub_analyze_profile,
        course_agent=stub_analyze_courses,
        planning_agent=planning_agent,
        validation_agent=invalid_validation,
        advisor_agent=stub_provide_advice,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )
    result = orchestrator.handle_message(_payload("Tolong susun rencana studi semester ini"))

    assert result["status"] == "success"
    assert planning_calls == 4
    assert result["data"]["plan_ids"] == []
    assert "Kuota kelas penuh" in result["data"]["response"]


def test_ambiguous_request_returns_clarification_without_running_agents(tmp_path):
    result = _orchestrator(tmp_path).handle_message(_payload("Bisa bantu saya?"))

    assert result["status"] == "needs_clarification"
    assert result["data"]["agents_used"] == ["orchestrator_agent"]
    assert result["data"]["clarification_questions"]


def test_unmatched_request_uses_intent_classifier_fallback(tmp_path):
    classified_messages = []

    def classify(message):
        classified_messages.append(message)
        return "profile"

    result = _orchestrator(tmp_path, intent_classifier=classify).handle_message(
        _payload("Tolong tampilkan ringkasan studi saya")
    )

    assert result["status"] == "success"
    assert result["data"]["intent"] == "profile"
    assert classified_messages == ["Tolong tampilkan ringkasan studi saya"]
    assert "profile_agent" in result["data"]["agents_used"]


def test_llm_intent_classifier_parses_supported_json(monkeypatch):
    import sys
    from types import SimpleNamespace

    class FakeAgent:
        def __init__(self, *, model, system_prompt, callback_handler):
            assert model == "test-model"
            assert "intent" in system_prompt
            assert callback_handler is None

        def __call__(self, prompt):
            assert "Tolong tampilkan ringkasan studi saya" in prompt
            return '{"intent":"profile"}'

    monkeypatch.setitem(sys.modules, "strands", SimpleNamespace(Agent=FakeAgent))
    monkeypatch.setitem(
        sys.modules,
        "config",
        SimpleNamespace(get_model=lambda: "test-model"),
    )

    assert _classify_intent_with_llm(
        "Tolong tampilkan ringkasan studi saya"
    ) == "profile"


def test_llm_intent_classifier_rejects_unsupported_intent(monkeypatch):
    import sys
    from types import SimpleNamespace

    class FakeAgent:
        def __init__(self, *, model, system_prompt, callback_handler):
            assert callback_handler is None

        def __call__(self, prompt):
            return '{"intent":"unsupported"}'

    monkeypatch.setitem(sys.modules, "strands", SimpleNamespace(Agent=FakeAgent))
    monkeypatch.setitem(
        sys.modules,
        "config",
        SimpleNamespace(get_model=lambda: "test-model"),
    )

    with pytest.raises(ValueError, match="tidak didukung"):
        _classify_intent_with_llm("Permintaan tidak terpetakan")


def test_keyword_intent_does_not_call_llm_fallback(tmp_path):
    def unexpected_fallback(_message):
        raise AssertionError("LLM fallback dipanggil meskipun kata kunci cocok")

    result = _orchestrator(
        tmp_path, intent_classifier=unexpected_fallback
    ).handle_message(_payload("Mata kuliah apa yang bisa saya ambil?"))

    assert result["status"] == "success"
    assert result["data"]["intent"] == "course_options"


def test_preference_update_is_kept_for_later_turns(tmp_path):
    orchestrator = _orchestrator(tmp_path)
    orchestrator.handle_message(_payload("Saya ingin mengambil 18 SKS"))

    memory_file = tmp_path / "memory" / "M001__test-session.json"
    saved = json.loads(memory_file.read_text(encoding="utf-8"))
    assert saved["preferences"]["preferred_credits"] == 18
