import json

from cli_onboarding import create_temporary_student_data
from tools.academic_data import DATA_DIR, read_records, use_data_dir
from tools.planning_tools import load_json


def test_cli_profile_is_written_only_to_temporary_data_directory(tmp_path):
    answers = iter(
        [
            "",  # entry year
            "",  # current semester
            "",  # GPA
            "",  # latest IPS
            "",  # transfer credits
            "UNKNOWN:A",  # invalid course code is rejected
            "",  # default history
            "",  # preferred credits
            "",  # graduation target
            "AI Engineer",
            "AI, Data",
            "senin,selasa",
            "jumat 08:00-12:00;",
            "y",
            "IF201,IF202",
            "2",
            "Python, Machine Learning",
        ]
    )
    temporary_data_dir = tmp_path / "temporary-data"
    original_student_count = len(read_records("students.json", "students"))
    prompts = []

    def respond(prompt):
        prompts.append(prompt)
        return next(answers)

    student_id = create_temporary_student_data(
        DATA_DIR, temporary_data_dir, respond
    )

    with use_data_dir(temporary_data_dir):
        students = read_records("students.json", "students")
        records = read_records("academic_records.json", "academic_records")
        preferences = read_records("student_preferences.json", "preferences")
        assert load_json("curriculum.json")["curricula"][0]["curriculum_id"] == "K2024"

    assert any(student["student_id"] == student_id for student in students)
    assert student_id.startswith("TMP-")
    assert any(record["student_id"] == student_id for record in records)
    preference = next(item for item in preferences if item["student_id"] == student_id)
    assert preference["career_goal"] == "AI Engineer"
    assert preference["preferred_days"] == ["senin", "selasa"]
    assert preference["unavailable_times"] == [
        {"day": "jumat", "start_time": "08:00", "end_time": "12:00"}
    ]
    assert preference["strict_schedule"] is True
    assert preference["requested_courses"] == ["IF201", "IF202"]
    assert preference["max_class_days_per_week"] == 2
    assert preference["competencies"] == ["Python", "Machine Learning"]
    assert len(read_records("students.json", "students")) == original_student_count
    assert all("[" not in prompt and "]" not in prompt for prompt in prompts)
    assert any("Target lulus pada semester" in prompt for prompt in prompts)
    assert any("Tujuan karier (bisa kosong)" in prompt for prompt in prompts)
    assert any("contoh: AI, Machine Learning" in prompt for prompt in prompts)
    assert any("Mata kuliah yang ingin diprioritaskan" in prompt for prompt in prompts)
    assert any("Batas maksimal hari kuliah" in prompt for prompt in prompts)
    assert not any("ID demo" in prompt for prompt in prompts)

    stored_student_data = json.loads(
        (temporary_data_dir / "students.json").read_text(encoding="utf-8")
    )
    assert any(
        student["student_id"] == student_id
        for student in stored_student_data["students"]
    )
