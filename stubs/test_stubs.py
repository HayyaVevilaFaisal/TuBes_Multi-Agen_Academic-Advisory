"""Jalankan dari root: python -m stubs.test_stubs"""
from stubs.agent_stubs import (
    analyze_profile, analyze_courses, generate_study_plan,
    validate_study_plan, provide_advice,
)


def main():
    student_id = "M001"
    profile = analyze_profile({
        "student_id": student_id,
        "target_academic_year": "2026/2027",
        "target_term": "genap",
    })
    assert profile["status"] == "success"
    profile_data = profile["data"]
    assert profile_data is not None

    course = analyze_courses({
        "profile": profile_data,
        "target_academic_year": "2026/2027",
        "target_term": "genap",
    })
    assert course["status"] == "success"
    course_data = course["data"]
    assert course_data is not None

    preferences = {
        "preferred_credits": 21,
        "graduation_target_semester": 8,
        "interests": ["Artificial Intelligence"],
        "career_goal": "AI Engineer",
        "unavailable_times": [],
        "preferred_days": ["senin", "selasa"],
        "strict_schedule": False,
    }
    planning = generate_study_plan({
        "profile": profile_data,
        "course_analysis": course_data,
        "preferences": preferences,
        "planning_mode": "semester",
    })
    assert planning["status"] == "success"
    planning_data = planning["data"]
    assert planning_data is not None
    plan = planning_data["semester_plans"][0]

    validation_payload = {
        "student_id": student_id,
        "profile": profile_data,
        "plan": plan,
        "target_academic_year": "2026/2027",
        "target_term": "genap",
    }
    valid = validate_study_plan(validation_payload)
    invalid = validate_study_plan(validation_payload, simulate_invalid=True)
    assert valid["data"] is not None and valid["data"]["is_valid"] is True
    assert invalid["data"] is not None and invalid["data"]["is_valid"] is False

    advisor = provide_advice({
        "student_id": student_id,
        "question": "Bagaimana jika IF201 ditunda?",
        "analysis_type": "what_if",
        "profile": profile_data,
        "preferences": preferences,
        "validated_plans": [plan],
        "graduation_plan": None,
        "what_if_change": {"action": "delay_course", "course_code": "IF201"},
    })
    assert advisor["status"] == "success"
    print("BERHASIL: 5 stub agen dan 2 kondisi validasi dapat dipanggil.")
    print("Catatan: hasil berasal dari mock JSON, bukan LLM atau tools asli.")


if __name__ == "__main__":
    main()
