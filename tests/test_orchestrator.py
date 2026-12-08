import json

from agents.orchestrator_agent import AcademicOrchestrator
from stubs.agent_stubs import provide_advice as stub_provide_advice


def _orchestrator(tmp_path):
    return AcademicOrchestrator(
        advisor_agent=stub_provide_advice,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )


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
    assert "IF201" in result["data"]["response"]
    assert "course_offerings.json" in result["sources"]


def test_plan_workflow_validates_and_persists_result(tmp_path):
    orchestrator = _orchestrator(tmp_path)
    result = orchestrator.handle_message(_payload("Tolong susun rencana studi semester ini"))

    assert result["status"] == "success"
    assert result["data"]["intent"] == "study_plan"
    assert "validasi lulus" in result["data"]["response"]
    assert result["data"]["plan_ids"] == ["PLAN001"]
    memory_file = tmp_path / "memory" / "M001__test-session.json"
    saved = json.loads(memory_file.read_text(encoding="utf-8"))
    assert saved["validated_plans"][0]["plan_id"] == "PLAN001"


def test_graduation_request_runs_planning_validation_and_advisor(tmp_path):
    orchestrator = AcademicOrchestrator(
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
    assert "advisor_agent" in result["data"]["agents_used"]
    assert "IF201" in result["data"]["response"]
    assert result["data"]["plan_ids"] == ["PLAN001"]


def test_what_if_delay_rebuilds_validates_and_shares_simulated_plan(tmp_path):
    captured = {}

    def advisor(payload):
        captured.update(payload)
        result = _simple_advisor(payload)
        result["data"]["recommendation"] = "Menunda IF201 dapat dipertimbangkan."
        result["data"]["reasons"] = [
            "IF201 adalah prasyarat IF202.",
            "Menghindari SKS di bawah target.",
        ]
        return result

    orchestrator = AcademicOrchestrator(
        advisor_agent=advisor,
        memory_dir=tmp_path / "memory",
        log_path=tmp_path / "logs" / "agent_activity.jsonl",
    )
    result = orchestrator.handle_message(
        _payload("Bagaimana jika IF201 ditunda?", session_id="delay-session")
    )

    assert result["status"] == "success"
    assert "Rencana awal PLAN001: IF201, IF202 (6 SKS)." in result["data"]["response"]
    assert "Rencana simulasi PLAN001-WHATIF: IF202 (3 SKS)." in result["data"]["response"]
    assert "Validasi simulasi: lulus." in result["data"]["response"]
    assert "Fakta data untuk IF202: Tidak memiliki prasyarat pada data simulasi." in result["data"]["response"]
    assert "18 SKS di bawah preferensi 21 SKS." in result["data"]["response"]
    assert "Saran tambahan Advisor AI (narasi model, bukan hasil validasi)" in result["data"]["response"]
    assert "Alasan: IF201 adalah prasyarat IF202." not in result["data"]["response"]
    assert "Menghindari SKS di bawah target." not in result["data"]["response"]
    assert captured["what_if_plan"]["plan_id"] == "PLAN001-WHATIF"
    assert captured["what_if_plan"]["total_sks"] == 3
    assert [course["course_code"] for course in captured["what_if_plan"]["courses"]] == [
        "IF202"
    ]
    assert captured["what_if_validation"]["is_valid"] is True
    assert any(
        course["course_code"] == "IF202"
        and "Tidak memiliki prasyarat" in course["reason"]
        for course in captured["course_analysis"]["eligible_courses"]
    )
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
    assert saved["last_what_if"]["plan"]["total_sks"] == 3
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
    assert "Jalur karier: AI Engineer (CAR001)." in response
    assert "IF301 (3 SKS, jenis pilihan), IF302 (3 SKS, jenis pilihan)" in response
    assert "Jumlah SKS mata kuliah rekomendasi yang tercatat di katalog: 6 SKS pilihan." in response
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
        planning_agent=planning_agent,
        validation_agent=invalid_validation,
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


def test_preference_update_is_kept_for_later_turns(tmp_path):
    orchestrator = _orchestrator(tmp_path)
    orchestrator.handle_message(_payload("Saya ingin mengambil 18 SKS"))

    memory_file = tmp_path / "memory" / "M001__test-session.json"
    saved = json.loads(memory_file.read_text(encoding="utf-8"))
    assert saved["preferences"]["preferred_credits"] == 18
