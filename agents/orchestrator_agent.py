"""Centralized routing, coordination, session memory, and activity logging."""

# import modul untuk mengolah JSON, teks, waktu, file, dan tipe fungsi.
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

# mengambil kontrak input-output seluruh agen dari schemas.py.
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
# mengambil fungsi stub sebagai pengganti sementara agen yang belum diimplementasikan.
from stubs.agent_stubs import (
    analyze_courses as stub_analyze_courses,
    analyze_profile as stub_analyze_profile,
    generate_study_plan as stub_generate_study_plan,
    validate_study_plan as stub_validate_study_plan,
)

# mendefinisikan tipe fungsi untuk menjaga kesesuaian input-output setiap agen.
ProfileFunction = Callable[[ProfileInput], ProfileOutput]
CourseFunction = Callable[[CourseInput], CourseOutput]
PlanningFunction = Callable[[PlanningInput], PlanningOutput]
ValidationFunction = Callable[[ValidationInput], ValidationOutput]
AdvisorFunction = Callable[[AdvisorInput], AdvisorOutput]

# menentukan direktori proyek, nama hari, dan pola kode mata kuliah.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DAY_NAMES = ("senin", "selasa", "rabu", "kamis", "jumat", "sabtu")
COURSE_CODE = re.compile(r"\b[A-Z]{2,}\d{3,}\b", re.IGNORECASE)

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
        data_dir: Path = PROJECT_ROOT / "data",
        memory_dir: Path = PROJECT_ROOT / "memory" / "sessions",
        log_path: Path = PROJECT_ROOT / "logs" / "agent_activity.jsonl",
    ) -> None:
        self.profile_agent = profile_agent or stub_analyze_profile
        self.course_agent = course_agent or stub_analyze_courses
        self.planning_agent = planning_agent or stub_generate_study_plan
        self.validation_agent = validation_agent or stub_validate_study_plan
        if advisor_agent is None:
            from agents.advisor_agent import provide_advice

            advisor_agent = provide_advice
        self.advisor_agent = advisor_agent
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
        intent = _classify_intent(payload["user_message"])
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
                valid_plans = [
                    plan
                    for plan in (
                        planning_data.get("semester_plans", [])
                        if planning_data
                        else previous_plans
                    )
                    if self._plan_is_valid(plan, validations, previous_plans)
                ]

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
                    change = _what_if_change(payload["user_message"], valid_plans or previous_plans)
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
                                change, valid_plans or previous_plans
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

                    if advice_type != "what_if" or what_if_validation is not None:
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
                        if intent == "what_if":
                            response = _what_if_response(
                                valid_plans or previous_plans,
                                what_if_plan,
                                what_if_validation,
                                course_analysis or {},
                                preferences,
                                advisor_data,
                            )
                        elif intent in {"career", "credit_check"}:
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
                                )
                                + "\n"
                                + response
                            )
        # memanggil Profile Agent, lalu agen lain sesuai intent yang dikenali.
                else:
                    status = "success"
                    response = _compose_response(
                        intent, profile, course_analysis, planning_data, validations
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
            if all(item.get("is_valid") is True for item in validations):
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


# Fungsi: Menyusun jawaban untuk hasil profil, pilihan mata kuliah, dan rencana studi.
def _compose_response(
    intent: str,
    profile: dict[str, Any],
    course_data: dict[str, Any] | None,
    planning_data: dict[str, Any] | None,
    validations: list[dict[str, Any]],
) -> str:
    if intent == "profile":
        return (
            f"Semester {profile['current_semester']}; IPK {profile['gpa']}; "
            f"IPS terakhir {profile.get('latest_ips')}; "
            f"{profile['total_credits_passed']} SKS lulus dari data profil. "
            f"Batas pengambilan saat ini {profile['max_sks']} SKS."
        )
    if intent == "course_options":
        assert course_data is not None
        eligible = course_data.get("eligible_courses", [])
        if not eligible:
            return "Tidak ada mata kuliah eligible pada data penawaran yang tersedia."
        return "Mata kuliah yang dapat dipertimbangkan: " + "; ".join(
            f"{item['course_code']} ({item['credits']} SKS, prioritas {item['priority']})"
            for item in eligible
        )
    assert planning_data is not None
    plans = planning_data.get("semester_plans", [])
    lines = []
    if not plans:
        if not planning_data.get("graduation_plan"):
            return "Planning Agent tidak menghasilkan alternatif rencana studi."
        lines.append("Planning Agent tidak menghasilkan rencana semester saat ini.")
    for plan in plans:
        validation = next(
            (
                item
                for item in validations
                if item.get("plan_id") == plan.get("plan_id")
            ),
            None,
        )
        course_codes = ", ".join(
            item["course_code"] for item in plan.get("courses", [])
        )
        lines.append(
            f"{plan['plan_id']}: {course_codes} — {plan['total_sks']} SKS; "
            f"validasi {'lulus' if validation and validation.get('is_valid') else 'belum valid'}."
        )
        if validation and not validation.get("is_valid"):
            lines.extend(
                f"  Pelanggaran: {item['message']}"
                for item in validation.get("violations", [])
            )
    graduation = planning_data.get("graduation_plan")
    if graduation:
        lines.append(
            "Perkiraan kelulusan: "
            f"semester {graduation.get('estimated_graduation_semester')}; "
            f"target feasible={graduation.get('feasible')}."
        )
        lines.extend(f"Asumsi: {item}" for item in graduation.get("assumptions", []))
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

    lines = ["Informasi berdasarkan data yang tersedia:"]
    if selected_path is None:
        lines.append("Data career_mapping tidak memiliki jalur yang cocok dengan preferensi.")
    else:
        lines.append(
            f"Jalur karier: {selected_path.get('career_name')} "
            f"({selected_path.get('career_id')})."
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
                details.append(
                    f"{code} ({credits} SKS, jenis {category})"
                )
                if isinstance(credits, int):
                    category_totals[category] = (
                        category_totals.get(category, 0) + credits
                    )
        lines.append(
            "Mata kuliah yang direkomendasikan career_mapping: "
            + (", ".join(details) if details else "tidak tercantum")
            + "."
        )
        if category_totals:
            lines.append(
                "Jumlah SKS mata kuliah rekomendasi yang tercatat di katalog: "
                + ", ".join(
                    f"{credits} SKS {category}"
                    for category, credits in sorted(category_totals.items())
                )
                + ". Ini bukan hasil validasi syarat kelulusan."
            )
        if curriculum and curriculum.get("catalog_scope") != "complete":
            lines.append(
                "Katalog kurikulum bersifat parsial; daftar dan total SKS di atas "
                "bukan bukti pemenuhan syarat kelulusan."
            )

    progress = profile.get("graduation_credit_progress")
    if isinstance(progress, dict):
        total = progress.get("total_credits", {})
        elective = progress.get("elective_credits", {})
        required = progress.get("required_course_credits", {})
        if isinstance(total, dict):
            lines.append(
                "Progres SKS total dari profil: "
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
                "Progres SKS pilihan: minimum "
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
                "Progres mata kuliah wajib yang diketahui: "
                f"{required.get('known_passed')} SKS lulus; "
                "sisa total wajib "
                f"{required_remaining_text}."
            )
        if progress.get("status") != "complete":
            lines.append(
                "Kesimpulan pemenuhan SKS wajib/pilihan belum dapat dipastikan "
                "karena data progres atau kurikulum belum lengkap."
            )
        for limitation in progress.get("limitations", []):
            lines.append(f"Batasan data: {limitation}")
        if progress.get("rules_official") is False:
            lines.append("Aturan SKS yang digunakan berstatus simulasi, bukan resmi.")
    elif rule is None or rule.get("is_official") is False:
        lines.append(
            "Pemenuhan syarat SKS belum dapat diverifikasi dari data resmi yang tersedia."
        )

    credit_verification_requested = any(
        term in question.casefold()
        for term in ("sks", "kredit", "wajib", "pilihan", "memenuhi", "syarat kelulusan")
    )
    if credit_verification_requested:
        if (
            isinstance(credit_validation, dict)
            and credit_validation.get("status") == "verified"
            and credit_validation.get("rules_official") is True
        ):
            lines.append("Hasil validasi SKS resmi:")
            for field, label in (
                ("total_credits_satisfied", "Syarat SKS total"),
                ("required_course_credits_satisfied", "Syarat SKS wajib"),
                ("elective_credits_satisfied", "Syarat SKS pilihan"),
            ):
                value = credit_validation.get(field)
                if isinstance(value, bool):
                    lines.append(f"{label}: {'terpenuhi' if value else 'belum terpenuhi'}.")
                else:
                    lines.append(f"{label}: belum dapat dipastikan.")
        else:
            lines.append(
                "Hasil validasi SKS: belum dapat diverifikasi secara resmi."
            )
            if isinstance(credit_validation, dict):
                for limitation in credit_validation.get("limitations", []):
                    if isinstance(limitation, str):
                        lines.append(f"Batasan validasi: {limitation}")
            lines.append(
                "Narasi bebas Advisor AI tidak ditampilkan untuk pemeriksaan ini "
                "karena belum ada hasil validasi resmi yang membuktikan pemenuhan SKS."
            )
    else:
        recommendation = advisor_data.get("recommendation")
        if isinstance(recommendation, str) and recommendation.strip():
            lines.append(
                "Saran tambahan Advisor AI (narasi model, belum diverifikasi): "
                + recommendation.strip()
            )
        lines.extend(
            f"Alasan dari Advisor AI (narasi model): {item}"
            for item in advisor_data.get("reasons", [])
            if isinstance(item, str) and item.strip()
        )
        lines.extend(
            f"Langkah dari Advisor AI (narasi model): {item}"
            for item in advisor_data.get("next_steps", [])
            if isinstance(item, str) and item.strip()
        )
    return "\n".join(lines)


def _what_if_response(
    baseline_plans: list[dict[str, Any]],
    simulated_plan: dict[str, Any],
    validation: dict[str, Any],
    course_analysis: dict[str, Any],
    preferences: dict[str, Any],
    advisor_data: dict[str, Any],
) -> str:
    baseline_id = simulated_plan["plan_id"].removesuffix("-WHATIF")
    baseline = next(
        (plan for plan in baseline_plans if plan.get("plan_id") == baseline_id),
        None,
    )
    baseline_courses = (
        ", ".join(course["course_code"] for course in baseline.get("courses", []))
        if baseline
        else "tidak tersedia"
    )
    simulated_courses = ", ".join(
        course["course_code"] for course in simulated_plan.get("courses", [])
    ) or "tidak ada"
    simulated_course_codes = {
        course.get("course_code") for course in simulated_plan.get("courses", [])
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
    delayed_label = ", ".join(code for code in delayed_courses if code) or "mata kuliah"
    lines = [
        f"Simulasi penundaan {delayed_label}:",
        (
            f"Rencana awal {baseline_id}: {baseline_courses} "
            f"({baseline.get('total_sks', 0)} SKS)."
            if baseline
            else "Rencana awal tidak ditemukan pada memory sesi."
        ),
        (
            f"Rencana simulasi {simulated_plan['plan_id']}: "
            f"{simulated_courses} ({simulated_plan.get('total_sks', 0)} SKS)."
        ),
    ]

    is_valid = validation.get("is_valid")
    if is_valid is True:
        lines.append("Validasi simulasi: lulus.")
    else:
        lines.append("Validasi simulasi: tidak lulus.")
        lines.extend(
            f"Pelanggaran: {item.get('message', 'Detail tidak tersedia.')}"
            for item in validation.get("violations", [])
        )

    for course in course_analysis.get("eligible_courses", []):
        if course.get("course_code") in {
            item.get("course_code") for item in simulated_plan.get("courses", [])
        }:
            lines.append(
                f"Fakta data untuk {course['course_code']}: {course.get('reason', 'alasan tidak tersedia')}."
            )

    preferred_credits = preferences.get("preferred_credits")
    simulated_credits = simulated_plan.get("total_sks")
    if isinstance(preferred_credits, int) and isinstance(simulated_credits, int):
        difference = preferred_credits - simulated_credits
        if difference > 0:
            lines.append(
                f"Beban simulasi {simulated_credits} SKS, "
                f"{difference} SKS di bawah preferensi {preferred_credits} SKS."
            )
        elif difference < 0:
            lines.append(
                f"Beban simulasi {simulated_credits} SKS, "
                f"{abs(difference)} SKS di atas preferensi {preferred_credits} SKS."
            )
        else:
            lines.append(
                f"Beban simulasi sama dengan preferensi, yaitu {preferred_credits} SKS."
            )

    lines.append(
        "Data saat ini tidak memastikan apakah mata kuliah yang ditunda "
        "ditawarkan pada semester berikutnya."
    )

    recommendation = advisor_data.get("recommendation")
    if isinstance(recommendation, str) and recommendation.strip():
        lines.append(
            "Saran tambahan Advisor AI (narasi model, bukan hasil validasi): "
            + recommendation.strip()
        )
    lines.extend(
        f"Langkah tambahan Advisor AI (narasi model): {item}"
        for item in advisor_data.get("next_steps", [])
        if isinstance(item, str) and item.strip()
    )
    return "\n".join(lines)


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
