"""Centralized routing, coordination, session memory, and activity logging."""

# import modul untuk mengolah JSON, teks, waktu, file, dan tipe fungsi.
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

# mengambil kontrak input-output seluruh agen dari schemas.py.
from agents.agent_utils import result_text
from schemas import (
    AdvisorInput,
    AdvisorOutput,
    CourseInput,
    CourseOutput,
    OrchestratorInput,
    OrchestratorOutput,
    PlanningInput,
    PlanningOutput,
    ProfileInput,
    ProfileOutput,
    ValidationInput,
    ValidationOutput,
)

#mengimpor agen-agen yang ada untuk analisis profil, mata kuliah, perencanaan studi, dan validasi rencana studi.
from agents.course_analysis_agent import analyze_courses
from agents.planning_agent import generate_study_plan
from agents.profile_agent import analyze_profile
from agents.validation_agent import validate_study_plan

# mendefinisikan tipe fungsi untuk menjaga kesesuaian input-output setiap agen.
ProfileFunction = Callable[[ProfileInput], ProfileOutput]
CourseFunction = Callable[[CourseInput], CourseOutput]
PlanningFunction = Callable[[PlanningInput], PlanningOutput]
ValidationFunction = Callable[[ValidationInput], ValidationOutput]
AdvisorFunction = Callable[[AdvisorInput], AdvisorOutput]
IntentClassifier = Callable[[str], str | None]

# menentukan direktori proyek, nama hari, dan pola kode mata kuliah.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DAY_NAMES = ("senin", "selasa", "rabu", "kamis", "jumat", "sabtu")
COURSE_CODE = re.compile(r"\b[A-Z]{2,}\d{3,}\b", re.IGNORECASE)
_NON_BLOCKING_DEMO_LIMITATIONS = {
    "Aturan akademik belum berstatus resmi; validasi tidak dapat dianggap sebagai bukti kelulusan.",
    "Katalog kurikulum tidak lengkap; validasi akademik tidak dapat dianggap menyeluruh.",
}


def _is_demo_limitation_only(validation: dict[str, Any]) -> bool:
    violations = validation.get("violations")
    return isinstance(violations, list) and bool(violations) and all(
        isinstance(item, dict)
        and item.get("code") == "data_missing"
        and not item.get("course_codes")
        and not item.get("class_ids")
        and item.get("message") in _NON_BLOCKING_DEMO_LIMITATIONS
        for item in violations
    )


# memetakankata kunci pesan mahasiswa ke jenis permintaan (intent).
ROUTES = {
    "credit_check": (
        "memenuhi kebutuhan sks",
        "kebutuhan sks wajib",
        "sks wajib dan pilihan",
        "pemenuhan sks",
        "progres sks",
        "cek progres sks",
        "cek sks kelulusan",
        "syarat sks kelulusan",
        "sisa sks wajib",
        "sisa sks pilihan",
        "berapa sks wajib",
        "berapa sks pilihan",
    ),
    "graduation_plan": ("hingga lulus", "sampai lulus", "target lulus", "target kelulusan"),
    "what_if": (
        "what-if", "what if", "bagaimana jika", "dampak jika", "ditunda",
        "menunda", "tidak lulus", "gagal", "kurangi sks", "mengurangi beban studi",
        "mengulang",
    ),
    "career": ("karier", "karir", "peminatan", "spesialisasi", "ai engineer", "career"),
    "recovery": (
        "academic recovery", "pemulihan akademik", "kesulitan akademik",
        "banyak mata kuliah belum lulus",
    ),
    "study_plan": ("rencana studi", "susun rencana", "rencana kuliah", "ambil semester"),
    "course_options": (
        "mata kuliah apa", "mk yang bisa", "bisa diambil", "dapat diambil",
        "kelas tersedia", "ditawarkan",
    ),
    "profile": (
        "kondisi akademik", "kemajuan studi", "ipk", "ips", "sks lulus",
        "persyaratan lulus", "analisis akademik",
    ),
    "refresh_plan": ("jadwal berubah", "kelas penuh", "kuota", "perubahan jadwal"),
}


# membuat pengecualian khusus untuk menghentikan alur saat agen gagal atau meminta klarifikasi.
class _AgentStopped(Exception):
    def __init__(self, status: str, message: str | None, sources: list[str]):
        super().__init__(message or status)
        self.status = status
        self.message = message
        self.sources = sources


# kelas utama yang mengatur koordinasi
class AcademicOrchestrator:
    """Coordinates the existing agent contracts; agents are injectable for integration."""

    # menghubungkan agen dan menentukan lokasi data, memory, serta log.
    def __init__(
        self,
        *,
        profile_agent: ProfileFunction | None = None,
        course_agent: CourseFunction | None = None,
        planning_agent: PlanningFunction | None = None,
        validation_agent: ValidationFunction | None = None,
        advisor_agent: AdvisorFunction | None = None,
        intent_classifier: IntentClassifier | None = None,
        data_dir: Path = PROJECT_ROOT / "data",
        memory_dir: Path = PROJECT_ROOT / "memory" / "sessions",
        log_path: Path = PROJECT_ROOT / "logs" / "agent_activity.jsonl",
    ) -> None:
        #mengatur agen yang digunakan; jika tidak diberikan, gunakan agen default dari modul masing-masing.
        self.profile_agent = (
            profile_agent if profile_agent is not None else analyze_profile
        )
        self.course_agent = course_agent if course_agent is not None else analyze_courses
        self.planning_agent = (
            planning_agent if planning_agent is not None else generate_study_plan
        )
        self.validation_agent = (
            validation_agent if validation_agent is not None else validate_study_plan
        )
        if advisor_agent is None:
            from agents.advisor_agent import provide_advice

            advisor_agent = provide_advice
        self.advisor_agent = advisor_agent
        self.intent_classifier = (
            intent_classifier
            if intent_classifier is not None
            else _classify_intent_with_llm
        )
        self.data_dir = Path(data_dir)
        self.memory_dir = Path(memory_dir)
        self.log_path = Path(log_path)

    # menerima pesan mahasiswa dan mengoordinasikan proses hingga respons akhir.
    def handle_message(self, payload: OrchestratorInput) -> OrchestratorOutput:
        # mengambilserta memvalidasi identitas mahasiswa dan sesi.
        student_id = payload["student_id"]
        session_id = payload["session_id"]
        try:
            _validate_id(student_id, "student_id")
            _validate_id(session_id, "session_id")
        except ValueError as error:
            return _error_output(student_id, session_id, str(error))

        # memuat memory sesi dan preferensi mahasiswa lalu memeriksa validitasnya.
        state_path = self.memory_dir / f"{student_id}__{session_id}.json"
        try:
            state = _load_state(state_path)
            preferences = state.get("preferences")
            if preferences is None:
                preferences = _load_preferences(self.data_dir, student_id)
            _validate_preferences(preferences)
            if preferences["student_id"] != student_id:
                raise ValueError("student_id pada preferensi tidak cocok dengan sesi.")
        except (OSError, ValueError, KeyError) as error:
            return _error_output(student_id, session_id, str(error))

        # memperbaharui preferensi dari pesan, mengenali intent, dan menyiapkan catatan proses.
        preferences = _update_preferences(preferences, payload["user_message"])
        try:
            intent = _classify_intent(payload["user_message"])
            if intent is None:
                intent = self.intent_classifier(payload["user_message"])
        except (OSError, ValueError) as error:
            return _error_output(
                student_id,
                session_id,
                f"Intent tidak dapat diklasifikasikan: {error}",
            )
        traces: list[dict[str, Any]] = []
        sources = ["student_preferences.json"]
        agents_used = ["orchestrator_agent"]
        questions: list[str] = []
        profile: dict[str, Any] | None = None
        course_analysis: dict[str, Any] | None = None
        planning_data: dict[str, Any] | None = None
        validations: list[dict[str, Any]] = []
        advisor_data: dict[str, Any] | None = None
        what_if_plan: dict[str, Any] | None = None
        what_if_validation: dict[str, Any] | None = None
        graduation_credit_validation: dict[str, Any] | None = None

        # klarifikasi jika tujuan pesan mahasiswa tidak terdeteksi.
        if intent is None:
            questions.append(
                "Apakah Anda ingin melihat kondisi akademik, mencari mata kuliah, "
                "menyusun rencana studi, atau membahas karier/keputusan tertentu?"
            )
            response = questions[0]
            status = "needs_clarification"
        else:
            try:
        # memanggil Profile Agent, lalu agen lain sesuai intent yang dikenali.
                profile = self._profile(payload, traces, sources, agents_used)
                previous_plans = state.get("validated_plans", [])
                credit_check_target_courses = (
                    _career_course_codes(self.data_dir, preferences)
                    if intent == "credit_check"
                    else []
                )
                if intent == "credit_check":
                    sources.append("career_mapping.json")
                if intent in {"course_options", "study_plan", "graduation_plan", "what_if", "recovery", "refresh_plan", "credit_check"}:
                    course_analysis = self._courses(
                        payload, profile, traces, sources, agents_used
                    )

        # memanggil Planner Agent untuk menjalankan penyusunan dan validasi rencana studi untuk permintaan terkait perencanaan.
                if intent in {"study_plan", "graduation_plan", "refresh_plan", "credit_check"}:
                    planning_data, validations = self._plan_and_validate(
                        payload,
                        profile,
                        course_analysis,
                        preferences,
                        "graduation"
                        if intent in {"graduation_plan", "credit_check"}
                        else "semester",
                        traces,
                        sources,
                        agents_used,
                        credit_check_target_courses=credit_check_target_courses,
                    )
        # membuat rencana awal untuk analisis what-if bila belum ada rencana sebelumnya.
                elif intent == "what_if" and not previous_plans:
                    planning_data, validations = self._plan_and_validate(
                        payload,
                        profile,
                        course_analysis,
                        preferences,
                        "semester",
                        traces,
                        sources,
                        agents_used,
                    )

        # memilih rencana studi yang sudah tervalidasi.
                available_plans = (
                    planning_data.get("semester_plans", [])
                    if planning_data
                    else previous_plans
                )
                valid_plans = [
                    plan
                    for plan in available_plans
                    if self._plan_is_valid(plan, validations, previous_plans)
                ]
                simulation_plans = [
                    plan
                    for plan in available_plans
                    if self._plan_is_valid(plan, validations, previous_plans)
                    or self._plan_has_only_demo_limitations(plan, validations)
                ]
                what_if_baseline = valid_plans or simulation_plans or previous_plans

        # memanggil Advisor Agent untuk konsultasi karier, what-if, recovery, dan kelulusan.
                if intent in {
                    "career", "what_if", "recovery", "graduation_plan", "general",
                    "credit_check",
                }:
                    advice_type = {
                        "career": "career",
                        "what_if": "what_if",
                        "recovery": "recovery",
                        "graduation_plan": "general",
                        "general": "general",
                        "credit_check": (
                            "career" if preferences.get("career_goal") else "general"
                        ),
                    }[intent]
                    graduation_credit_validation = next(
                        (
                            validation["graduation_credit_validation"]
                            for validation in validations
                            if isinstance(validation.get("graduation_credit_validation"), dict)
                        ),
                        None,
                    )
        # mendeteksi perubahan what-if lalu membangun dan memvalidasi rencana simulasi.
                    change = _what_if_change(payload["user_message"], what_if_baseline)
                    simulation_error = None
                    if advice_type == "what_if":
                        if change is None:
                            if _is_sks_reduction(payload["user_message"]):
                                simulation_error = (
                                    "Batas SKS baru yang ingin dianalisis berapa?"
                                )
                            else:
                                simulation_error = (
                                    "Mata kuliah mana yang dimaksud? Mohon sertakan "
                                    "kode mata kuliah, misalnya IF201."
                                )
                        else:
                            what_if_plan, simulation_error = _build_what_if_plan(
                                change, what_if_baseline
                            )

                        if simulation_error is None and what_if_plan is not None:
                            validation_result = self._invoke(
                                "validation_agent",
                                self.validation_agent,
                                {
                                    "student_id": student_id,
                                    "profile": profile,
                                    "plan": what_if_plan,
                                    "target_academic_year": payload["target_academic_year"],
                                    "target_term": payload["target_term"],
                                },
                                traces,
                                sources,
                                agents_used,
                            )
                            what_if_validation = _required_data(
                                validation_result, "validation_agent"
                            )
                        else:
                            questions.append(simulation_error or "Simulasi what-if gagal.")
                            status = "needs_clarification"
                            response = questions[-1]

                    if advice_type == "what_if":
                        if what_if_validation is not None:
                            status = "success"
                            response = _what_if_response(
                                what_if_baseline,
                                what_if_plan,
                                what_if_validation,
                                course_analysis or {},
                                preferences,
                                data_dir=self.data_dir,
                                curriculum_id=profile.get("curriculum_id"),
                                target_academic_year=payload["target_academic_year"],
                                target_term=payload["target_term"],
                                baseline_is_verified=bool(valid_plans or previous_plans),
                                course_names=_course_name_map(
                                    self.data_dir, profile.get("curriculum_id")
                                ),
                            )
                    else:
        # menyusun input Advisor Agent dari profil, preferensi, rencana, dan konteks percakapan.
                        advisor_payload: AdvisorInput = {
                            "student_id": student_id,
                            "question": _with_recent_context(
                                payload["user_message"], state.get("turns", [])
                            ),
                            "analysis_type": advice_type,
                            "profile": profile,
                            "preferences": preferences,
                            "validated_plans": valid_plans or previous_plans,
                            "graduation_plan": (
                                planning_data.get("graduation_plan")
                                if planning_data
                                else state.get("graduation_plan")
                            ),
                            "what_if_change": change,
                            "course_analysis": course_analysis or {},
                            "what_if_plan": what_if_plan,
                            "what_if_validation": what_if_validation,
                            "graduation_credit_validation": graduation_credit_validation,
                        }
        # memanggil Advisor Agent serta menyiapkan respons rekomendasinya.
                        advisor_result = self._invoke(
                            "advisor_agent",
                            self.advisor_agent,
                            advisor_payload,
                            traces,
                            sources,
                            agents_used,
                        )
                        advisor_data = _required_data(advisor_result, "advisor_agent")
                        status = "success"
                        if intent in {"career", "credit_check"}:
                            sources.extend(
                                ["curriculum.json", "academic_rules.json"]
                            )
                            response = _career_advice_response(
                                self.data_dir,
                                profile,
                                preferences,
                                advisor_data,
                                payload["user_message"],
                                graduation_credit_validation,
                            )
                        else:
                            response = _advice_response(advisor_data)
                        if intent == "graduation_plan" and planning_data is not None:
                            response = (
                                _compose_response(
                                    intent,
                                    profile,
                                    course_analysis,
                                    planning_data,
                                    validations,
                                    _course_name_map(
                                        self.data_dir, profile.get("curriculum_id")
                                    ),
                                )
                                + "\n"
                                + response
                            )
        # memanggil Profile Agent, lalu agen lain sesuai intent yang dikenali.
                else:
                    status = "success"
                    response = _compose_response(
                        intent,
                        profile,
                        course_analysis,
                        planning_data,
                        validations,
                        _course_name_map(
                            self.data_dir, profile.get("curriculum_id")
                        ),
                    )

        # Fungsi: Menyimpan rencana studi terbaru ke state sesi.
                if planning_data is not None:
                    state["graduation_plan"] = planning_data.get("graduation_plan")
                if valid_plans:
                    state["validated_plans"] = valid_plans
                if what_if_plan is not None and what_if_validation is not None:
                    state["last_what_if"] = {
                        "change": change,
                        "plan": what_if_plan,
                        "validation": what_if_validation,
                    }
        # Fungsi: Menangani status agen yang berhenti dan kesalahan saat pemrosesan.
            except _AgentStopped as stopped:
                status = stopped.status
                response = stopped.message or "Agen meminta informasi tambahan."
                sources.extend(stopped.sources)
                if status == "needs_clarification":
                    questions.append(response)
            except (OSError, ValueError, KeyError) as error:
                status = "error"
                response = f"Permintaan tidak dapat diproses: {error}"

        # Fungsi: Menambahkan jejak pemrosesan Orchestrator Agent.
        traces.append(
            {
                "agent": "orchestrator_agent",
                "status": status,
                "tools_called": ["classify_intent", "load_preferences", "session_memory"],
                "summary": f"Intent {intent or 'unknown'} diproses dengan status {status}.",
            }
        )
        # Fungsi: Menyusun data keluaran berisi respons, agen yang digunakan, dan pertanyaan klarifikasi.
        data = {
            "student_id": student_id,
            "session_id": session_id,
            "intent": intent or "unknown",
            "response": response,
            "agents_used": agents_used,
            "traces": traces,
            "plan_ids": [
                plan["plan_id"]
                for plan in (state.get("validated_plans", []))
                if isinstance(plan, dict) and isinstance(plan.get("plan_id"), str)
            ],
            "clarification_questions": questions,
        }

        # Fungsi: Menyimpan hingga sepuluh giliran percakapan terakhir dan mencatat aktivitas ke log.
        turn = {
            "user": payload["user_message"],
            "assistant": response,
            "intent": intent or "unknown",
        }
        state["student_id"] = student_id
        state["session_id"] = session_id
        state["preferences"] = preferences
        state["turns"] = (state.get("turns", []) + [turn])[-10:]
        _save_state(state_path, state)
        _append_log(
            self.log_path,
            {
                "timestamp": datetime.now().astimezone().isoformat(),
                "student_id": student_id,
                "session_id": session_id,
                "intent": intent or "unknown",
                "status": status,
                "traces": traces,
            },
        )
        # Fungsi: Mengembalikan respons akhir sesuai kontrak OrchestratorOutput.
        return {
            "status": status,
            "agent": "orchestrator_agent",
            "data": data,
            "message": None if status == "success" else response,
            "sources": list(dict.fromkeys(sources)),
        }

    # Fungsi: Memanggil Profile Agent untuk memperoleh kondisi akademik mahasiswa.
    def _profile(
        self,
        payload: OrchestratorInput,
        traces: list[dict[str, Any]],
        sources: list[str],
        agents_used: list[str],
    ) -> dict[str, Any]:
        result = self._invoke(
            "profile_agent",
            self.profile_agent,
            {
                "student_id": payload["student_id"],
                "target_academic_year": payload["target_academic_year"],
                "target_term": payload["target_term"],
            },
            traces,
            sources,
            agents_used,
        )
        return _required_data(result, "profile_agent")

    # Fungsi: Memanggil Course Analysis Agent untuk memperoleh analisis mata kuliah.
    def _courses(
        self,
        payload: OrchestratorInput,
        profile: dict[str, Any],
        traces: list[dict[str, Any]],
        sources: list[str],
        agents_used: list[str],
    ) -> dict[str, Any]:
        result = self._invoke(
            "course_analysis_agent",
            self.course_agent,
            {
                "profile": profile,
                "target_academic_year": payload["target_academic_year"],
                "target_term": payload["target_term"],
            },
            traces,
            sources,
            agents_used,
        )
        return _required_data(result, "course_analysis_agent")

    # Fungsi: Memanggil Planning Agent dan Validation Agent, dengan maksimal tiga kali revisi.
    def _plan_and_validate(
        self,
        payload: OrchestratorInput,
        profile: dict[str, Any],
        course_analysis: dict[str, Any],
        preferences: dict[str, Any],
        planning_mode: str,
        traces: list[dict[str, Any]],
        sources: list[str],
        agents_used: list[str],
        *,
        credit_check_target_courses: list[str] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        planning_payload: PlanningInput = {
            "profile": profile,
            "course_analysis": course_analysis,
            "preferences": preferences,
            "planning_mode": planning_mode,
        }
        if credit_check_target_courses:
            planning_payload["credit_check_target_courses"] = credit_check_target_courses
        planning_data: dict[str, Any] = {}
        validations: list[dict[str, Any]] = []

        for revision in range(4):
            if revision:
                planning_payload["revision_feedback"] = [
                    violation
                    for validation in validations
                    for violation in validation.get("violations", [])
                ]
            result = self._invoke(
                "planning_agent",
                self.planning_agent,
                planning_payload,
                traces,
                sources,
                agents_used,
            )
            planning_data = _required_data(result, "planning_agent")
            plans = planning_data.get("semester_plans", [])
            validations = []
            for plan in plans:
                validation_result = self._invoke(
                    "validation_agent",
                    self.validation_agent,
                    {
                        "student_id": payload["student_id"],
                        "profile": profile,
                        "plan": plan,
                        "target_academic_year": payload["target_academic_year"],
                        "target_term": payload["target_term"],
                        "graduation_plan": planning_data.get("graduation_plan"),
                        "credit_check_target_courses": credit_check_target_courses or [],
                    },
                    traces,
                    sources,
                    agents_used,
                )
                validations.append(_required_data(validation_result, "validation_agent"))
            if all(
                item.get("is_valid") is True or _is_demo_limitation_only(item)
                for item in validations
            ):
                break
            if revision == 3:
                break
        return planning_data, validations

    # Fungsi: Memanggil suatu agen, memvalidasi status respons, dan mencatat jejak eksekusinya.
    def _invoke(
        self,
        name: str,
        function: Callable[[Any], dict[str, Any]],
        payload: Any,
        traces: list[dict[str, Any]],
        sources: list[str],
        agents_used: list[str],
    ) -> dict[str, Any]:
        try:
            #memanggil agen dengan payload yang diberikan dan menangkap hasilnya.
            result = function(payload)
        except ValueError as error:
            traces.append(
                {
                    "agent": name,
                    "status": "error",
                    "tools_called": [],
                    "summary": str(error),
                }
            )
            if name not in agents_used:
                agents_used.append(name)
            raise
        status = result.get("status")
        if status not in {"success", "needs_clarification", "error"}:
            raise ValueError(f"{name} mengembalikan status yang tidak dikenal.")
        result_sources = result.get("sources", [])
        if not isinstance(result_sources, list):
            raise ValueError(f"{name}.sources harus berupa daftar.")
        sources.extend(source for source in result_sources if isinstance(source, str))
        message = result.get("message")
        result_data = result.get("data")
        summary = message or f"{name} selesai dengan status {status}."
        if isinstance(result_data, dict) and "is_valid" in result_data:
            summary = (
                f"Rencana {result_data.get('plan_id')} "
                f"{'valid' if result_data['is_valid'] else 'tidak valid'}; "
                f"{len(result_data.get('violations', []))} pelanggaran."
            )
        traces.append(
            {
                "agent": name,
                "status": status,
                "tools_called": [],
                "summary": summary,
            }
        )
        if name not in agents_used:
            agents_used.append(name)
        if status != "success":
            raise _AgentStopped(status, message, result_sources)
        return result

    # Fungsi: Memeriksa apakah suatu rencana telah dinyatakan valid atau tersimpan sebagai rencana valid sebelumnya.
    @staticmethod
    def _plan_is_valid(
        plan: dict[str, Any],
        validations: list[dict[str, Any]],
        previous_plans: list[dict[str, Any]],
    ) -> bool:
        for validation in validations:
            if validation.get("plan_id") == plan.get("plan_id"):
                return validation.get("is_valid") is True
        return plan in previous_plans

    @staticmethod
    def _plan_has_only_demo_limitations(
        plan: dict[str, Any], validations: list[dict[str, Any]]
    ) -> bool:
        validation = next(
            (
                item
                for item in validations
                if item.get("plan_id") == plan.get("plan_id")
            ),
            None,
        )
        if validation is None:
            return False
        return _is_demo_limitation_only(validation)


# Fungsi: Memeriksa agar ID mahasiswa/sesi memiliki format aman dan sesuai aturan.
def _validate_id(value: str, field: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
        raise ValueError(f"{field} hanya boleh berisi huruf, angka, titik, garis bawah, dan strip.")
    if value in {".", ".."}:
        raise ValueError(f"{field} tidak valid.")


# Fungsi: Membaca data memory sesi dari file JSON jika sudah tersedia.
def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as file:
        state = json.load(file)
    if not isinstance(state, dict):
        raise ValueError(f"Format session memory tidak valid: {path}")
    return state


# Fungsi: Mengambil preferensi mahasiswa yang cocok dengan student_id dari JSON.
def _load_preferences(data_dir: Path, student_id: str) -> dict[str, Any]:
    path = data_dir / "student_preferences.json"
    with path.open("r", encoding="utf-8") as file:
        content = json.load(file)
    if not isinstance(content, dict) or not isinstance(content.get("preferences"), list):
        raise ValueError("Format data/student_preferences.json tidak valid.")
    for item in content["preferences"]:
        if isinstance(item, dict) and item.get("student_id") == student_id:
            return item
    raise ValueError(f"Preferensi untuk mahasiswa {student_id} tidak ditemukan.")


# Fungsi: Memastikan struktur dan tipe data preferensi mengikuti kontrak.
def _validate_preferences(preferences: Any) -> None:
    required = {
        "student_id", "preferred_credits", "graduation_target_semester", "interests",
        "career_goal", "preferred_days", "unavailable_times", "strict_schedule",
    }
    if not isinstance(preferences, dict) or not required.issubset(preferences):
        raise ValueError("Data preferensi tidak sesuai kontrak schemas.Preferences.")
    if not isinstance(preferences["preferred_credits"], int):
        raise ValueError("preferred_credits harus berupa integer.")
    if not isinstance(preferences["student_id"], str):
        raise ValueError("student_id pada preferensi harus berupa string.")
    if preferences["graduation_target_semester"] is not None and not isinstance(
        preferences["graduation_target_semester"], int
    ):
        raise ValueError("graduation_target_semester harus berupa integer atau null.")
    if not isinstance(preferences["interests"], list) or not all(
        isinstance(item, str) for item in preferences["interests"]
    ):
        raise ValueError("interests harus berupa daftar string.")
    if not isinstance(preferences["preferred_days"], list) or not all(
        isinstance(item, str) for item in preferences["preferred_days"]
    ):
        raise ValueError("preferred_days harus berupa daftar string.")
    if not isinstance(preferences["unavailable_times"], list):
        raise ValueError("unavailable_times harus berupa daftar.")
    if not isinstance(preferences["strict_schedule"], bool):
        raise ValueError("strict_schedule harus berupa boolean.")
    requested_courses = preferences.get("requested_courses", [])
    if not isinstance(requested_courses, list) or not all(
        isinstance(code, str) and COURSE_CODE.fullmatch(code)
        for code in requested_courses
    ):
        raise ValueError("requested_courses harus berupa daftar kode mata kuliah.")
    max_days = preferences.get("max_class_days_per_week")
    if max_days is not None and (
        isinstance(max_days, bool)
        or not isinstance(max_days, int)
        or not 1 <= max_days <= 6
    ):
        raise ValueError("max_class_days_per_week harus berupa integer antara 1 dan 6.")
    competencies = preferences.get("competencies", [])
    if not isinstance(competencies, list) or not all(
        isinstance(item, str) for item in competencies
    ):
        raise ValueError("competencies harus berupa daftar string.")


# Fungsi: Mendeteksi permintaan perubahan SKS, target lulus, dan jadwal dari pesan mahasiswa.
def _update_preferences(preferences: dict[str, Any], message: str) -> dict[str, Any]:
    updated = dict(preferences)
    sks_match = re.search(
        r"\b(?:ingin|mau|prefer|target|maksimal|maksimum|batasi)\b"
        r".{0,30}?\b(\d{1,2})\s*sks\b",
        message,
        re.IGNORECASE,
    )
    if sks_match:
        updated["preferred_credits"] = int(sks_match.group(1))

    if "lulus" in message.casefold():
        semester_match = re.search(r"\bsemester\s+(\d{1,2})\b", message, re.IGNORECASE)
        if semester_match and any(
            word in message.casefold() for word in ("target", "ingin", "mau", "lulus")
        ):
            updated["graduation_target_semester"] = int(semester_match.group(1))

    if any(term in message.casefold() for term in ("prefer", "lebih suka", "pilih hari")):
        selected_days = [
            day for day in DAY_NAMES if re.search(rf"\b{day}\b", message, re.IGNORECASE)
        ]
        if selected_days:
            updated["preferred_days"] = selected_days
    if "lebih fleksibel" in message.casefold():
        updated["strict_schedule"] = False
    elif "jadwal harus" in message.casefold() or "jadwal wajib" in message.casefold():
        updated["strict_schedule"] = True
    return updated


# Fungsi: Menentukan intent menggunakan kata kunci dari ROUTES.
def _classify_intent(message: str) -> str | None:
    normalized = message.casefold()
    for intent, phrases in ROUTES.items():
        if any(phrase in normalized for phrase in phrases):
            return intent
    if any(term in normalized for term in ("saran", "rekomendasi", "nasihat")):
        return "general"
    return None

# Menggunakan LLM untuk mengklasifikasikan intent mahasiswa dengan prompt sistem yang jelas.
def _classify_intent_with_llm(message: str) -> str | None:
    import httpx
    from ollama import ResponseError
    from strands import Agent

    from config import get_model

    system_prompt = """\
Klasifikasikan permintaan mahasiswa ke tepat satu intent yang didukung sistem.
Jangan menjawab pertanyaan atau mengarang data. Pilih hanya dari:
- profile: kondisi atau kemajuan akademik mahasiswa
- course_options: mata kuliah/kelas yang dapat diambil pada semester target
- study_plan: rencana studi semester target
- graduation_plan: rencana studi hingga lulus atau target kelulusan
- credit_check: pemeriksaan pemenuhan SKS wajib/pilihan atau SKS kelulusan
- what_if: konsekuensi jika menunda, gagal, mengulang, atau mengurangi beban SKS
- career: peminatan atau rekomendasi karier
- recovery: strategi pemulihan akademik
- refresh_plan: memperbarui rencana karena perubahan jadwal, kuota, atau penawaran
- general: pertanyaan akademik umum yang memerlukan Advisor

Jika permintaan ambigu, di luar cakupan, atau tidak cocok dengan intent di atas,
gunakan null. Kembalikan hanya JSON dengan bentuk {"intent": "profile"} atau
{"intent": null}.
"""
    try:
        result = Agent(
            model=get_model(),
            system_prompt=system_prompt,
            callback_handler=None,
        )(json.dumps({"user_message": message}, ensure_ascii=False))
    except (httpx.HTTPError, ResponseError) as error:
        raise ValueError(
            f"Ollama gagal mengklasifikasikan intent: {error}"
        ) from error

    text = result_text(result).strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[:-3].strip()

    parsed = json.loads(text)
    if not isinstance(parsed, dict) or set(parsed) != {"intent"}:
        raise ValueError(
            "Klasifikasi intent harus berupa objek JSON dengan field intent."
        )
    intent = parsed["intent"]
    allowed_intents = set(ROUTES) | {"general"}
    if intent is None:
        return None
    if not isinstance(intent, str) or intent not in allowed_intents:
        raise ValueError(f"Intent hasil LLM tidak didukung: {intent!r}.")
    return intent


# Fungsi: Mengubah permintaan what-if menjadi aksi terstruktur seperti gagal, ulang, tunda, atau kurangi SKS.
def _what_if_change(
    message: str, plans: list[dict[str, Any]]
) -> dict[str, Any] | None:
    normalized = message.casefold()
    code_match = COURSE_CODE.search(message)
    course_code = code_match.group(0).upper() if code_match else None
    if course_code is None:
        courses = list(
            dict.fromkeys(
                item.get("course_code")
                for plan in plans
                for item in plan.get("courses", [])
                if isinstance(item, dict) and isinstance(item.get("course_code"), str)
            )
        )
        if len(courses) == 1:
            course_code = courses[0]

    if _is_sks_reduction(message):
        match = re.search(r"\b(\d{1,2})\s*sks\b", normalized)
        if not match:
            return None
        return {"action": "reduce_sks", "new_sks_limit": int(match.group(1))}
    if "tidak lulus" in normalized or "gagal" in normalized:
        action = "fail_course"
    elif "mengulang" in normalized or "ulang" in normalized:
        action = "retake_course"
    else:
        action = "delay_course"
    if not course_code:
        return None
    return {"action": action, "course_code": course_code}


def _build_what_if_plan(
    change: dict[str, Any], plans: list[dict[str, Any]]
) -> tuple[dict[str, Any] | None, str | None]:
    if change.get("action") != "delay_course":
        return None, "Simulasi what-if saat ini hanya mendukung penundaan mata kuliah."

    course_code = change.get("course_code")
    for plan in plans:
        courses = plan.get("courses", [])
        if not any(
            isinstance(course, dict) and course.get("course_code") == course_code
            for course in courses
        ):
            continue

        remaining_courses = [
            dict(course)
            for course in courses
            if isinstance(course, dict) and course.get("course_code") != course_code
        ]
        simulated_plan = {
            **plan,
            "plan_id": f"{plan['plan_id']}-WHATIF",
            "courses": remaining_courses,
            "total_sks": sum(course.get("credits", 0) for course in remaining_courses),
            "rationale": (
                f"{plan.get('rationale', '').strip()} "
                f"Simulasi: {course_code} ditunda dan tidak diambil pada semester ini."
            ).strip(),
            "tradeoffs": [
                *plan.get("tradeoffs", []),
                "Ketersediaan mata kuliah pada semester berikutnya belum dipastikan.",
            ],
        }
        return simulated_plan, None

    return None, (
        f"{course_code} tidak ditemukan pada rencana semester yang tervalidasi, "
        "jadi dampak penundaannya belum dapat dihitung."
    )


# Fungsi: Mendeteksi apakah mahasiswa ingin mengurangi beban SKS.
def _is_sks_reduction(message: str) -> bool:
    normalized = message.casefold()
    return any(
        phrase in normalized
        for phrase in ("kurangi sks", "mengurangi sks", "mengurangi beban studi")
    )


# Fungsi: Menambahkan konteks dua giliran percakapan terakhir pada pertanyaan baru.
def _with_recent_context(message: str, turns: list[dict[str, Any]]) -> str:
    if not turns:
        return message
    recent = turns[-2:]
    snippets = [
        f"Mahasiswa sebelumnya: {turn['user']}\nRespons sistem sebelumnya: {turn['assistant']}"
        for turn in recent
        if isinstance(turn, dict)
        and isinstance(turn.get("user"), str)
        and isinstance(turn.get("assistant"), str)
    ]
    if not snippets:
        return message
    return message + "\n\nKonteks percakapan sebelumnya:\n" + "\n".join(snippets)


# Fungsi: Memastikan output agen memiliki objek data yang diperlukan.
def _required_data(result: dict[str, Any], agent: str) -> dict[str, Any]:
    data = result.get("data")
    if not isinstance(data, dict):
        raise ValueError(f"{agent} harus mengembalikan objek data.")
    return data


def _validation_status(validation: dict[str, Any] | None) -> str:
    if validation is None:
        return "belum tersedia"
    if validation.get("is_valid") is True:
        return "lulus"
    if _is_demo_limitation_only(validation):
        return "belum dapat diverifikasi secara resmi"
    return "ditemukan pelanggaran"


def _validation_issue_label(validation: dict[str, Any]) -> str:
    return (
        "Keterbatasan validasi"
        if _is_demo_limitation_only(validation)
        else "Pelanggaran"
    )


# Fungsi: Menyusun jawaban untuk hasil profil, pilihan mata kuliah, dan rencana studi.
def _compose_response(
    intent: str,
    profile: dict[str, Any],
    course_data: dict[str, Any] | None,
    planning_data: dict[str, Any] | None,
    validations: list[dict[str, Any]],
    course_names: dict[str, str] | None = None,
) -> str:
    course_name_map = course_names or {}
    if intent == "profile":
        return "\n".join(
            [
                "Kondisi akademik",
                f"- Semester saat ini: {profile['current_semester']}",
                f"- IPK: {profile['gpa']}",
                f"- IPS terakhir: {profile.get('latest_ips')}",
                f"- SKS lulus menurut data profil: {profile['total_credits_passed']}",
                f"- Batas pengambilan saat ini: {profile['max_sks']} SKS",
            ]
        )
    if intent == "course_options":
        assert course_data is not None
        eligible = course_data.get("eligible_courses", [])
        lines = ["Mata kuliah yang dapat dipertimbangkan"]
        if eligible:
            lines.extend(
                f"- {_eligible_course_summary(item, course_name_map)}"
                for item in eligible
            )
        else:
            lines.append("- Tidak ada mata kuliah eligible pada data penawaran.")
        ineligible = course_data.get("ineligible_courses", [])
        if ineligible:
            lines.extend(
                [
                    "",
                    "Tidak dapat diambil saat ini",
                    *(
                        f"- {_course_label(item['course_code'], course_name_map)}: "
                        f"{item['reason']}"
                        for item in ineligible
                    ),
                ]
            )
        return "\n".join(lines)

    assert planning_data is not None
    plans = planning_data.get("semester_plans", [])
    lines = ["Rencana studi"]
    if not plans:
        if not planning_data.get("graduation_plan"):
            return "Rencana studi\n- Planning Agent tidak menghasilkan alternatif."
        lines.extend(["", "- Tidak ada rencana untuk semester saat ini."])
    for index, plan in enumerate(plans, start=1):
        validation = next(
            (
                item
                for item in validations
                if item.get("plan_id") == plan.get("plan_id")
            ),
            None,
        )
        lines.extend(
            [
                "",
                f"Alternatif {index} — {plan['plan_id']}",
                f"- Beban: {plan['total_sks']} SKS",
                "- Mata kuliah:",
            ]
        )
        for item in plan.get("courses", []):
            course_code = item["course_code"]
            course_line = (
                f"  - {_course_label(course_code, course_name_map)} "
                f"({item['credits']} SKS)"
            )
            class_id = item.get("class_id")
            if isinstance(class_id, str) and class_id:
                course_line += f"; kelas {class_id}"
            lines.append(course_line)
        lines.append(f"- Status validasi: {_validation_status(validation)}.")
        if plan.get("rationale"):
            lines.append(f"- Ringkasan rencana: {plan['rationale']}")
        lines.extend(
            f"- Trade-off: {tradeoff}" for tradeoff in plan.get("tradeoffs", [])
        )
        if validation and not validation.get("is_valid"):
            lines.extend(
                f"- {_validation_issue_label(validation)}: {item['message']}"
                for item in validation.get("violations", [])
            )
    graduation = planning_data.get("graduation_plan")
    if graduation:
        lines.extend(
            [
                "",
                "Perkiraan kelulusan",
                f"- Semester perkiraan: "
                f"{graduation.get('estimated_graduation_semester')}",
                f"- Target feasible: {graduation.get('feasible')}",
            ]
        )
        lines.extend(
            f"- Asumsi: {item}" for item in graduation.get("assumptions", [])
        )
        lines.extend(
            f"- Batasan/risiko: {item}" for item in graduation.get("risks", [])
        )
    return "\n".join(lines)


def _course_label(course_code: str, course_names: dict[str, str]) -> str:
    course_name = course_names.get(course_code)
    if course_name:
        return f"{course_code} - {course_name}"
    return course_code


def _eligible_course_summary(
    course: dict[str, Any], course_names: dict[str, str]
) -> str:
    priority_labels = {"high": "tinggi", "medium": "sedang", "low": "rendah"}
    priority = priority_labels.get(course.get("priority"), "tidak diketahui")
    lines = [
        f"{_course_label(course['course_code'], course_names)} "
        f"({course['credits']} SKS; prioritas {priority})"
    ]
    for class_option in course.get("available_classes", []):
        schedules = ", ".join(
            f"{slot['day']} {slot['start_time']}-{slot['end_time']}"
            for slot in class_option.get("schedule", [])
        ) or "jadwal tidak tersedia"
        lines.append(
            f"  - Kelas {class_option['class_id']}: {schedules}; "
            f"sisa {class_option['available_seats']} kursi"
        )
    return "\n".join(lines)


# Fungsi: Menyusun keluaran Advisor Agent berupa rekomendasi, alasan, risiko, dan langkah berikutnya.
def _advice_response(data: dict[str, Any]) -> str:
    parts = [data["recommendation"]]
    parts.extend(f"Alasan: {item}" for item in data.get("reasons", []))
    parts.extend(f"Risiko: {item}" for item in data.get("risks", []))
    parts.extend(f"Langkah berikutnya: {item}" for item in data.get("next_steps", []))
    parts.extend(f"Asumsi: {item}" for item in data.get("assumptions", []))
    return "\n".join(parts)


def _career_path_for_preferences(
    data_dir: Path, preferences: dict[str, Any]
) -> dict[str, Any] | None:
    career_file = data_dir / "career_mapping.json"
    with career_file.open("r", encoding="utf-8") as file:
        career_data = json.load(file)
    career_paths = career_data.get("career_paths")
    if not isinstance(career_paths, list):
        raise ValueError("Format data/career_mapping.json tidak valid.")

    goal = preferences.get("career_goal")
    interests = {
        value.casefold()
        for value in preferences.get("interests", [])
        if isinstance(value, str)
    }
    selected_path = next(
        (
            path
            for path in career_paths
            if isinstance(path, dict)
            and isinstance(goal, str)
            and goal.casefold() == path.get("career_name", "").casefold()
        ),
        None,
    )
    if selected_path is None:
        selected_path = next(
            (
                path
                for path in career_paths
                if isinstance(path, dict)
                and path.get("specialization", "").casefold() in interests
            ),
            None,
        )
    if selected_path is None:
        return None
    return selected_path


def _career_course_codes(data_dir: Path, preferences: dict[str, Any]) -> list[str]:
    selected_path = _career_path_for_preferences(data_dir, preferences)
    if selected_path is None:
        return []
    courses = selected_path.get("recommended_courses", [])
    if not isinstance(courses, list) or not all(
        isinstance(code, str) for code in courses
    ):
        raise ValueError("recommended_courses pada career_mapping tidak valid.")
    return courses


def _course_name_map(data_dir: Path, curriculum_id: Any) -> dict[str, str]:
    with (data_dir / "curriculum.json").open("r", encoding="utf-8") as file:
        curriculum_data = json.load(file)
    curricula = curriculum_data.get("curricula") if isinstance(curriculum_data, dict) else None
    if not isinstance(curricula, list):
        raise ValueError("Format data/curriculum.json tidak valid.")
    curriculum = next(
        (
            item
            for item in curricula
            if isinstance(item, dict) and item.get("curriculum_id") == curriculum_id
        ),
        None,
    )
    if curriculum is None:
        return {}
    courses = curriculum.get("courses")
    if not isinstance(courses, list):
        raise ValueError("Daftar mata kuliah kurikulum tidak valid.")

    names: dict[str, str] = {}
    for course in courses:
        if not isinstance(course, dict):
            raise ValueError("Format mata kuliah kurikulum tidak valid.")
        course_code = course.get("course_code")
        course_name = course.get("course_name")
        if (
            isinstance(course_code, str)
            and isinstance(course_name, str)
            and course_name.strip()
        ):
            names[course_code] = course_name.strip()
    return names


def _career_advice_response(
    data_dir: Path,
    profile: dict[str, Any],
    preferences: dict[str, Any],
    advisor_data: dict[str, Any],
    question: str,
    credit_validation: dict[str, Any] | None = None,
) -> str:
    career_file = data_dir / "career_mapping.json"
    curriculum_file = data_dir / "curriculum.json"
    rules_file = data_dir / "academic_rules.json"
    with career_file.open("r", encoding="utf-8") as file:
        career_data = json.load(file)
    with curriculum_file.open("r", encoding="utf-8") as file:
        curriculum_data = json.load(file)
    with rules_file.open("r", encoding="utf-8") as file:
        rules_data = json.load(file)

    career_paths = career_data.get("career_paths")
    curricula = curriculum_data.get("curricula")
    rules = rules_data.get("academic_rules")
    if not isinstance(career_paths, list) or not isinstance(curricula, list):
        raise ValueError("Format data pemetaan karier atau kurikulum tidak valid.")
    if not isinstance(rules, list):
        raise ValueError("Format data/academic_rules.json tidak valid.")

    selected_path = _career_path_for_preferences(data_dir, preferences)
    curriculum_id = profile.get("curriculum_id")
    curriculum = next(
        (
            item
            for item in curricula
            if isinstance(item, dict) and item.get("curriculum_id") == curriculum_id
        ),
        None,
    )
    rule = next(
        (
            item
            for item in rules
            if isinstance(item, dict) and item.get("curriculum_id") == curriculum_id
        ),
        None,
    )

    lines = ["Ringkasan konsultasi karier"]
    if selected_path is None:
        lines.extend(
            [
                "",
                "Jalur karier",
                "- Data career_mapping tidak memiliki jalur yang cocok dengan preferensi.",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "Jalur karier",
                f"- Jalur karier: {selected_path.get('career_name')} "
                f"({selected_path.get('career_id')}).",
            ]
        )
        skills = selected_path.get("skills", [])
        if not isinstance(skills, list) or not all(
            isinstance(skill, str) for skill in skills
        ):
            raise ValueError("skills pada career_mapping tidak valid.")
        if skills:
            lines.extend(
                [
                    "",
                    "Keterampilan yang disarankan dari career_mapping",
                    *(f"- {skill}" for skill in skills),
                ]
            )
            competencies = preferences.get("competencies")
            if competencies is None:
                lines.extend(
                    [
                        "",
                        "Kecocokan kompetensi",
                        "- Data kompetensi mahasiswa belum tersedia; kesenjangan "
                        "keterampilan belum dapat dinilai.",
                    ]
                )
            elif not isinstance(competencies, list) or not all(
                isinstance(item, str) for item in competencies
            ):
                raise ValueError("competencies harus berupa daftar string.")
            else:
                known_competencies = {
                    item.strip().casefold() for item in competencies if item.strip()
                }
                matched = [
                    skill
                    for skill in skills
                    if skill.casefold() in known_competencies
                ]
                gaps = [
                    skill
                    for skill in skills
                    if skill.casefold() not in known_competencies
                ]
                lines.extend(["", "Kecocokan kompetensi"])
                lines.extend(
                    [f"- Sudah tercatat: {', '.join(matched)}."]
                    if matched
                    else ["- Belum ada keterampilan rekomendasi yang tercatat."]
                )
                lines.extend(
                    [f"- Perlu dikembangkan: {', '.join(gaps)}."]
                    if gaps
                    else ["- Seluruh keterampilan rekomendasi tercatat."]
                )
        course_codes = selected_path.get("recommended_courses", [])
        courses = curriculum.get("courses", []) if curriculum else []
        courses_by_code = {
            course.get("course_code"): course
            for course in courses
            if isinstance(course, dict)
        }
        details = []
        category_totals: dict[str, int] = {}
        for code in course_codes:
            course = courses_by_code.get(code)
            if course is None:
                details.append(f"{code} (detail tidak ada di katalog yang tersedia)")
            else:
                credits = course.get("credits")
                category = course.get("course_type", "tidak diketahui")
                course_name = course.get("course_name")
                course_label = (
                    f"{code} - {course_name}"
                    if isinstance(course_name, str) and course_name.strip()
                    else code
                )
                details.append(
                    f"{course_label} ({credits} SKS, jenis {category})"
                )
                if isinstance(credits, int):
                    category_totals[category] = (
                        category_totals.get(category, 0) + credits
                    )
        lines.extend(
            [
                "",
                "Mata kuliah rekomendasi",
                *(
                    [f"- {detail}" for detail in details]
                    if details
                    else ["- Tidak tercantum di career_mapping."]
                ),
            ]
        )
        if category_totals:
            lines.extend(
                [
                    "- Jumlah SKS yang tercatat di katalog: "
                    + ", ".join(
                        f"{credits} SKS {category}"
                        for category, credits in sorted(category_totals.items())
                    )
                    + ".",
                    "- Jumlah tersebut bukan hasil validasi syarat kelulusan.",
                ]
            )
        if curriculum and curriculum.get("catalog_scope") != "complete":
            lines.extend(
                [
                    "",
                    "Catatan",
                    "- Katalog kurikulum bersifat parsial; daftar dan total SKS "
                    "bukan bukti pemenuhan syarat kelulusan.",
                ]
            )
        lines.append(
            "- Pemetaan karier hanya memberi rekomendasi dan tidak menjamin mata "
            "kuliah ditawarkan pada semester target. Periksa penawaran dan "
            "jadwal kelas melalui menu 2."
        )

    progress = profile.get("graduation_credit_progress")
    if isinstance(progress, dict):
        lines.extend(["", "Progres akademik"])
        total = progress.get("total_credits", {})
        elective = progress.get("elective_credits", {})
        required = progress.get("required_course_credits", {})
        if isinstance(total, dict):
            lines.append(
                "- Progres SKS total: "
                f"{total.get('known_passed')} dari "
                f"{total.get('minimum_required')} SKS; "
                f"sisa tercatat {total.get('remaining')} SKS."
            )
        if isinstance(elective, dict):
            elective_remaining = elective.get("remaining")
            elective_remaining_text = (
                str(elective_remaining)
                if elective_remaining is not None
                else "belum dapat dihitung"
            )
            lines.append(
                "- Progres SKS pilihan: minimum "
                f"{elective.get('minimum_required')} SKS; "
                f"SKS lulus yang diketahui {elective.get('known_passed')}; "
                f"sisa {elective_remaining_text}."
            )
        if isinstance(required, dict):
            required_remaining = required.get("remaining")
            required_remaining_text = (
                str(required_remaining)
                if required_remaining is not None
                else "belum dapat dihitung"
            )
            lines.append(
                "- Progres mata kuliah wajib yang diketahui: "
                f"{required.get('known_passed')} SKS lulus; "
                "sisa total wajib "
                f"{required_remaining_text}."
            )
        if progress.get("status") != "complete":
            lines.append(
                "- Kesimpulan pemenuhan SKS wajib/pilihan belum dapat dipastikan "
                "karena data progres atau kurikulum belum lengkap."
            )
        for limitation in progress.get("limitations", []):
            lines.append(f"- Batasan data: {limitation}")
        if progress.get("rules_official") is False:
            lines.append("- Aturan SKS yang digunakan berstatus simulasi, bukan resmi.")
    elif rule is None or rule.get("is_official") is False:
        lines.extend(
            [
                "",
                "Progres akademik",
                "- Pemenuhan syarat SKS belum dapat diverifikasi dari data resmi "
                "yang tersedia.",
            ]
        )

    credit_verification_requested = any(
        term in question.casefold()
        for term in ("sks", "kredit", "wajib", "pilihan", "memenuhi", "syarat kelulusan")
    )
    if credit_verification_requested:
        lines.extend(["", "Pemeriksaan syarat SKS"])
        if (
            isinstance(credit_validation, dict)
            and credit_validation.get("status") == "verified"
            and credit_validation.get("rules_official") is True
        ):
            lines.append("- Hasil validasi SKS resmi:")
            for field, label in (
                ("total_credits_satisfied", "Syarat SKS total"),
                ("required_course_credits_satisfied", "Syarat SKS wajib"),
                ("elective_credits_satisfied", "Syarat SKS pilihan"),
            ):
                value = credit_validation.get(field)
                if isinstance(value, bool):
                    lines.append(
                        f"- {label}: "
                        f"{'terpenuhi' if value else 'belum terpenuhi'}."
                    )
                else:
                    lines.append(f"- {label}: belum dapat dipastikan.")
        else:
            lines.append(
                "- Hasil validasi SKS: belum dapat diverifikasi secara resmi."
            )
            if isinstance(credit_validation, dict):
                for limitation in credit_validation.get("limitations", []):
                    if isinstance(limitation, str):
                        lines.append(f"- Batasan validasi: {limitation}")
            lines.append(
                "- Narasi bebas Advisor AI tidak ditampilkan untuk pemeriksaan ini "
                "karena belum ada hasil validasi resmi yang membuktikan pemenuhan SKS."
            )
    else:
        recommendation = advisor_data.get("recommendation")
        if isinstance(recommendation, str) and recommendation.strip():
            lines.extend(
                [
                    "",
                    "Saran tambahan Advisor AI (narasi model, belum diverifikasi)",
                    f"- {recommendation.strip()}",
                ]
            )
        reasons = [
            item
            for item in advisor_data.get("reasons", [])
            if isinstance(item, str) and item.strip()
        ]
        if reasons:
            lines.extend(
                ["", "Alasan (narasi model)", *(f"- {item}" for item in reasons)]
            )
        next_steps = [
            item
            for item in advisor_data.get("next_steps", [])
            if isinstance(item, str) and item.strip()
        ]
        if next_steps:
            lines.extend(
                ["", "Langkah lanjutan (narasi model)", *(f"- {item}" for item in next_steps)]
            )
    return "\n".join(lines)


def _what_if_response(
    baseline_plans: list[dict[str, Any]],
    simulated_plan: dict[str, Any],
    validation: dict[str, Any],
    course_analysis: dict[str, Any],
    preferences: dict[str, Any],
    *,
    data_dir: Path,
    curriculum_id: Any,
    target_academic_year: str,
    target_term: str,
    baseline_is_verified: bool = True,
    course_names: dict[str, str],
) -> str:
    baseline_id = simulated_plan["plan_id"].removesuffix("-WHATIF")
    baseline = next(
        (plan for plan in baseline_plans if plan.get("plan_id") == baseline_id),
        None,
    )
    simulated_course_items = simulated_plan.get("courses", [])
    simulated_course_codes = {
        course.get("course_code") for course in simulated_course_items
    }
    delayed_courses = (
        [
            course.get("course_code")
            for course in baseline.get("courses", [])
            if course.get("course_code") not in simulated_course_codes
        ]
        if baseline
        else []
    )
    delayed_label = ", ".join(
        _course_label(code, course_names)
        for code in delayed_courses
        if isinstance(code, str)
    ) or "mata kuliah"
    lines = [
        "Simulasi perubahan rencana",
        f"- Perubahan: penundaan {delayed_label}",
        "",
        "Rencana awal",
    ]
    if baseline:
        lines.extend(
            [
                f"- ID: {baseline_id}",
                f"- Beban: {baseline.get('total_sks', 0)} SKS",
                "- Mata kuliah:",
            ]
        )
        lines.extend(
            f"  - {_course_label(course['course_code'], course_names)} "
            f"({course.get('credits', 0)} SKS)"
            for course in baseline.get("courses", [])
        )
    else:
        lines.append("- Rencana awal tidak ditemukan pada memory sesi.")

    lines.extend(
        [
            "",
            "Rencana simulasi",
            f"- ID: {simulated_plan['plan_id']}",
            f"- Beban: {simulated_plan.get('total_sks', 0)} SKS",
            "- Mata kuliah:",
        ]
    )
    lines.extend(
        f"  - {_course_label(course['course_code'], course_names)} "
        f"({course.get('credits', 0)} SKS)"
        for course in simulated_course_items
    )

    lines.extend(["", "Validasi simulasi"])
    if not baseline_is_verified:
        lines.append(
            "- Rencana awal hanya baseline simulasi; aturan atau katalog demo "
            "belum cukup untuk menyatakan rencana valid secara resmi."
        )

    is_valid = validation.get("is_valid")
    if is_valid is True:
        lines.append("- Status: lulus.")
    elif _is_demo_limitation_only(validation):
        lines.append(
            "- Status: belum dapat diverifikasi secara resmi karena aturan/"
            "katalog yang digunakan masih data demo."
        )
        lines.extend(
            f"- Keterbatasan: {item.get('message', 'Detail tidak tersedia.')}"
            for item in validation.get("violations", [])
        )
    else:
        lines.append("- Status: ditemukan pelanggaran.")
        lines.extend(
            f"- Pelanggaran: {item.get('message', 'Detail tidak tersedia.')}"
            for item in validation.get("violations", [])
        )

    fact_lines = []
    for course in course_analysis.get("eligible_courses", []):
        if course.get("course_code") in {
            item.get("course_code") for item in simulated_course_items
        }:
            reason = course.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                reason = "alasan tidak tersedia"
            reason = reason.strip().rstrip(".")
            fact_lines.append(
                f"- {_course_label(course['course_code'], course_names)}: "
                f"{reason}."
            )
    if fact_lines:
        lines.extend(["", "Fakta dari data", *fact_lines])

    preferred_credits = preferences.get("preferred_credits")
    simulated_credits = simulated_plan.get("total_sks")
    if isinstance(preferred_credits, int) and isinstance(simulated_credits, int):
        difference = preferred_credits - simulated_credits
        if difference > 0:
            credit_summary = (
                f"- Beban simulasi: {simulated_credits} SKS "
                f"({difference} SKS di bawah preferensi {preferred_credits} SKS)."
            )
        elif difference < 0:
            credit_summary = (
                f"- Beban simulasi: {simulated_credits} SKS "
                f"({abs(difference)} SKS di atas preferensi {preferred_credits} SKS)."
            )
        else:
            credit_summary = (
                f"- Beban simulasi sama dengan preferensi: {preferred_credits} SKS."
            )
        lines.extend(["", "Perbandingan beban SKS", credit_summary])

    impact_lines = _what_if_future_impact(
        data_dir,
        curriculum_id,
        delayed_courses,
        target_academic_year,
        target_term,
        course_names,
    )
    lines.extend(["", "Dampak ke prasyarat dan semester berikutnya", *impact_lines])
    lines.extend(
        [
            "",
            "Dampak pada target kelulusan",
            "- Penundaan mata kuliah dapat menggeser mata kuliah turunannya dan "
            "berisiko memengaruhi waktu kelulusan.",
            "- Semester kelulusan yang tepat belum dapat dipastikan karena katalog "
            "kurikulum parsial dan penawaran masa depan terbatas.",
        ]
    )

    return "\n".join(lines)


def _what_if_future_impact(
    data_dir: Path,
    curriculum_id: Any,
    delayed_courses: list[Any],
    academic_year: str,
    term: str,
    course_names: dict[str, str],
) -> list[str]:
    with (data_dir / "curriculum.json").open("r", encoding="utf-8") as file:
        curricula = json.load(file).get("curricula")
    with (data_dir / "course_offerings.json").open("r", encoding="utf-8") as file:
        offerings = json.load(file).get("offerings")
    if not isinstance(curricula, list) or not isinstance(offerings, list):
        raise ValueError("Format data kurikulum atau penawaran tidak valid.")
    curriculum = next(
        (
            item for item in curricula
            if isinstance(item, dict) and item.get("curriculum_id") == curriculum_id
        ),
        None,
    )
    courses = curriculum.get("courses", []) if curriculum else []
    current_key = _term_order(academic_year, term)
    delayed_codes = {
        code for code in delayed_courses if isinstance(code, str)
    }
    impact_lines = []

    def first_future_offering(course_code: str) -> str:
        later_offerings = [
            offering
            for offering in offerings
            if isinstance(offering, dict)
            and offering.get("course_code") == course_code
            and _term_order(
                offering.get("academic_year", ""), offering.get("term", "")
            ) > current_key
        ]
        later_offerings.sort(
            key=lambda offering: _term_order(
                offering.get("academic_year", ""), offering.get("term", "")
            )
        )
        if not later_offerings:
            return "belum tercatat"
        return (
            f"{later_offerings[0]['academic_year']} "
            f"{later_offerings[0]['term']}"
        )

    for code in sorted(delayed_codes):
        impact_lines.append(
            f"- Pengulangan {_course_label(code, course_names)}: penawaran "
            f"berikutnya yang tercatat {first_future_offering(code)}."
        )

    for course in courses:
        if not isinstance(course, dict):
            continue
        code = course.get("course_code")
        prerequisite_groups = course.get("prerequisites", [])
        if not isinstance(code, str) or not isinstance(prerequisite_groups, list):
            continue
        if any(
            isinstance(group, dict)
            and bool(set(group.get("any_of", [])) & delayed_codes)
            for group in prerequisite_groups
        ):
            first_term = first_future_offering(code)
            requirement = (
                "mata kuliah wajib"
                if course.get("course_type") == "wajib"
                else "mata kuliah turunan"
            )
            impact_lines.append(
                f"- {_course_label(code, course_names)} ({requirement}) mensyaratkan "
                f"{', '.join(sorted(delayed_codes))}; penawaran berikutnya yang "
                f"tercatat: {first_term}."
            )
    if not any(
        line.startswith("- ") and "mensyaratkan " in line
        for line in impact_lines
    ):
        impact_lines.append(
            "- Tidak ditemukan mata kuliah turunan langsung dalam katalog demo."
        )
    return impact_lines


def _term_order(academic_year: Any, term: Any) -> int:
    if not isinstance(academic_year, str) or not re.fullmatch(
        r"\d{4}/\d{4}", academic_year
    ):
        return -1
    term_order = {"ganjil": 0, "pendek": 1, "genap": 2}
    if term not in term_order:
        return -1
    return int(academic_year[:4]) * 3 + term_order[term]


# Fungsi: Menyimpan memory dan riwayat sesi ke file JSON.
def _save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# Fungsi: Menambahkan satu catatan aktivitas per baris ke file log JSONL.
def _append_log(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event, ensure_ascii=False) + "\n")


# Fungsi: Membentuk respons standar ketika permintaan gagal diproses.
def _error_output(
    student_id: str, session_id: str, message: str
) -> OrchestratorOutput:
    return {
        "status": "error",
        "agent": "orchestrator_agent",
        "data": {
            "student_id": student_id,
            "session_id": session_id,
            "intent": "unknown",
            "response": f"Permintaan tidak dapat diproses: {message}",
            "agents_used": ["orchestrator_agent"],
            "traces": [
                {
                    "agent": "orchestrator_agent",
                    "status": "error",
                    "tools_called": [],
                    "summary": message,
                }
            ],
            "plan_ids": [],
            "clarification_questions": [],
        },
        "message": message,
        "sources": [],
    }
