"""Kontrak antaragen Kelompok 9 (Python 3.12).

Skema adalah kesepakatan rancangan, bukan implementasi agen atau peraturan UNPAR.
TypedDict membantu IDE/type-checker; tidak memvalidasi JSON saat runtime.
"""
from typing import Generic, Literal, NotRequired, TypeVar, TypedDict

Status = Literal["success", "needs_clarification", "error"]
Day = Literal["senin", "selasa", "rabu", "kamis", "jumat", "sabtu"]
Priority = Literal["high", "medium", "low"]
PlanType = Literal["semester", "graduation"]
AdviceType = Literal["what_if", "career", "recovery", "general"]

T = TypeVar("T")


class AgentResponse(TypedDict, Generic[T]):
    status: Status
    agent: str
    data: T | None
    message: str | None
    sources: list[str]  # contoh: ["curriculum.json", "academic_rules.json"]


class CourseGrade(TypedDict):
    course_code: str
    grade: str
    credits: int
    term: str  # contoh: "2025/2026-genap"


class TimeSlot(TypedDict):
    day: Day
    start_time: str  # HH:MM, waktu lokal
    end_time: str    # HH:MM


class Preferences(TypedDict):
    preferred_credits: int
    graduation_target_semester: int | None
    interests: list[str]
    career_goal: str | None
    unavailable_times: list[TimeSlot]
    preferred_days: list[Day]
    strict_schedule: bool  # True: blok jadwal wajib; False: preferensi
    requested_courses: NotRequired[list[str]]
    max_class_days_per_week: NotRequired[int | None]
    competencies: NotRequired[list[str]]


class ClassOption(TypedDict):
    class_id: str
    available_seats: int
    schedule: list[TimeSlot]


class EligibleCourse(TypedDict):
    course_code: str
    credits: int
    priority: Priority
    reason: str
    available_classes: list[ClassOption]
    course_type: NotRequired[Literal["wajib", "pilihan"]]


class IneligibleCourse(TypedDict):
    course_code: str
    reason_code: str  # contoh: prerequisite_missing / not_offered / already_passed
    reason: str


class CreditProgressBreakdown(TypedDict):
    minimum_required: int | None
    known_passed: int | None
    remaining: int | None


class GraduationCreditProgress(TypedDict):
    status: Literal["complete", "incomplete", "unknown"]
    rules_official: bool
    total_credits: CreditProgressBreakdown
    required_course_credits: CreditProgressBreakdown
    elective_credits: CreditProgressBreakdown
    unclassified_transfer_credits: int
    catalog_complete: bool
    transcript_complete: bool
    limitations: list[str]


class PlanCourse(TypedDict):
    course_code: str
    class_id: str
    credits: int
    course_type: NotRequired[Literal["wajib", "pilihan"]]


class SemesterPlan(TypedDict):
    plan_id: str
    academic_year: str
    term: Literal["ganjil", "genap", "pendek"]
    total_sks: int
    courses: list[PlanCourse]
    rationale: str
    tradeoffs: list[str]


class FutureSemester(TypedDict):
    semester_number: int
    course_codes: list[str]
    estimated_sks: int
    assumption: str


class GraduationPlan(TypedDict):
    target_semester: int
    estimated_graduation_semester: int | None
    feasible: bool | None
    semesters: list[FutureSemester]
    risks: list[str]
    assumptions: list[str]


class Violation(TypedDict):
    code: Literal[
        "prerequisite", "sks_limit", "schedule_conflict", "not_offered",
        "quota_full", "academic_rule", "data_missing"
    ]
    message: str
    course_codes: list[str]
    class_ids: list[str]


class ProfileInput(TypedDict):
    student_id: str
    target_academic_year: str
    target_term: Literal["ganjil", "genap", "pendek"]


class ProfileData(TypedDict):
    student_id: str
    current_semester: int
    curriculum_id: str
    gpa: float
    latest_ips: float | None
    total_credits_passed: int
    max_sks: int
    passed_courses: list[str]
    failed_courses: list[str]
    incomplete_required_courses: list[str]
    graduation_requirements_remaining: list[str]
    graduation_credit_progress: NotRequired[GraduationCreditProgress]


ProfileOutput = AgentResponse[ProfileData]


class CourseInput(TypedDict):
    profile: ProfileData
    target_academic_year: str
    target_term: Literal["ganjil", "genap", "pendek"]


class CourseData(TypedDict):
    student_id: str
    eligible_courses: list[EligibleCourse]
    ineligible_courses: list[IneligibleCourse]
    data_as_of: str  # ISO date YYYY-MM-DD


CourseOutput = AgentResponse[CourseData]


class PlanningInput(TypedDict):
    profile: ProfileData
    course_analysis: CourseData
    preferences: Preferences
    planning_mode: PlanType
    revision_feedback: NotRequired[list[Violation]]
    credit_check_target_courses: NotRequired[list[str]]


class PlanningData(TypedDict):
    student_id: str
    semester_plans: list[SemesterPlan]  # beberapa alternatif bila tersedia
    graduation_plan: GraduationPlan | None
    assumptions: list[str]


PlanningOutput = AgentResponse[PlanningData]


class ValidationInput(TypedDict):
    student_id: str
    profile: ProfileData
    plan: SemesterPlan
    target_academic_year: str
    target_term: Literal["ganjil", "genap", "pendek"]
    graduation_plan: NotRequired[GraduationPlan | None]
    credit_check_target_courses: NotRequired[list[str]]


class GraduationCreditValidation(TypedDict):
    status: Literal["verified", "incomplete", "unknown"]
    rules_official: bool
    target_courses: list[str]
    total_credits_satisfied: bool | None
    required_course_credits_satisfied: bool | None
    elective_credits_satisfied: bool | None
    limitations: list[str]


class ValidationData(TypedDict):
    plan_id: str
    is_valid: bool
    violations: list[Violation]
    total_sks_checked: int
    checked_at: str  # ISO 8601
    graduation_credit_validation: NotRequired[GraduationCreditValidation]


ValidationOutput = AgentResponse[ValidationData]


class WhatIfChange(TypedDict):
    action: Literal["delay_course", "fail_course", "reduce_sks", "retake_course"]
    course_code: NotRequired[str]
    new_sks_limit: NotRequired[int]


class AdvisorInput(TypedDict):
    student_id: str
    question: str
    analysis_type: AdviceType
    profile: ProfileData
    preferences: Preferences
    validated_plans: list[SemesterPlan]
    graduation_plan: GraduationPlan | None
    what_if_change: WhatIfChange | None
    course_analysis: NotRequired[CourseData | None]
    what_if_plan: NotRequired[SemesterPlan | None]
    what_if_validation: NotRequired[ValidationData | None]
    graduation_credit_validation: NotRequired[GraduationCreditValidation | None]


class AdvisorData(TypedDict):
    analysis_type: AdviceType
    recommendation: str
    reasons: list[str]
    risks: list[str]
    suggested_course_codes: list[str]
    next_steps: list[str]
    assumptions: list[str]


AdvisorOutput = AgentResponse[AdvisorData]


class OrchestratorInput(TypedDict):
    student_id: str
    session_id: str
    user_message: str
    target_academic_year: str
    target_term: Literal["ganjil", "genap", "pendek"]


class AgentTrace(TypedDict):
    agent: str
    status: Status
    tools_called: list[str]
    summary: str


class OrchestratorData(TypedDict):
    student_id: str
    session_id: str
    intent: str
    response: str
    agents_used: list[str]
    traces: list[AgentTrace]
    plan_ids: list[str]
    clarification_questions: list[str]


OrchestratorOutput = AgentResponse[OrchestratorData]


# Disarankan: hasil setiap agen berupa dict sesuai output di atas.
# Jangan gunakan hasil LLM mentah sebagai pengganti validasi tools Python.
