"""CLI entry point for the academic advisory system."""

import argparse
import json
import tempfile
import uuid
from pathlib import Path
from typing import Any

from agents.orchestrator_agent import AcademicOrchestrator
from cli_onboarding import create_temporary_student_data
from tools.academic_data import use_data_dir


DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_TARGET_YEAR = "2026/2027"
DEFAULT_TARGET_TERM = "genap"
VALIDATION_SCENARIOS = (
    "prerequisite-missing",
    "schedule-conflict",
    "class-full",
    "class-cancelled",
)

SCENARIO_COMMANDS = {
    "/profile": "Tolong analisis kondisi akademik saya.",
    "/courses": "Mata kuliah apa yang bisa saya ambil?",
    "/plan": "Tolong susun rencana studi semester ini.",
    "/graduation": "Buat rencana studi hingga lulus.",
    "/career": "Saya tertarik karier AI Engineer, mata kuliah apa yang mendukung?",
    "/recovery": (
        "Saya mengalami kesulitan akademik dan memiliki mata kuliah belum lulus. "
        "Apa langkah pemulihan yang disarankan?"
    ),
    "/refresh": "Jadwal berubah, evaluasi ulang pilihan kelas dan validasinya.",
    "/credit-check": "Periksa progres SKS wajib dan pilihan saya.",
}

MENU_ACTIONS = {
    "1": SCENARIO_COMMANDS["/profile"],
    "2": SCENARIO_COMMANDS["/courses"],
    "3": SCENARIO_COMMANDS["/plan"],
    "4": SCENARIO_COMMANDS["/graduation"],
    "5": SCENARIO_COMMANDS["/career"],
    "6": SCENARIO_COMMANDS["/recovery"],
    "7": "Bagaimana jika ada perubahan pada rencana studi saya?",
    "8": SCENARIO_COMMANDS["/credit-check"],
    "9": SCENARIO_COMMANDS["/refresh"],
}


def _parse_cli_input(raw_message: str) -> tuple[str | None, str | None]:
    """Return a routed message and optional CLI action for slash commands."""
    message = raw_message.strip()
    if not message.startswith("/"):
        return (message or None), None

    command, _, arguments = message.partition(" ")
    command = command.casefold()
    if command in {"/help", "/examples"}:
        return None, command[1:]
    if command == "/what-if":
        if not arguments.strip():
            return "Bagaimana jika ada perubahan pada rencana studi saya?", None
        return f"Bagaimana jika {arguments.strip().rstrip('?')}?", None
    if command in SCENARIO_COMMANDS:
        return SCENARIO_COMMANDS[command], None
    return None, "unknown"


def _print_cli_help() -> None:
    print(
        "Perintah: /profile, /courses, /plan, /graduation, /career, "
        "/recovery, /what-if <kode MK dan perubahan>, /refresh, "
        "/credit-check, /examples, /bye, atau q.\n"
        "Pilih nomor dari menu atau ketik pertanyaan dengan bahasa sendiri. "
        "Gunakan --validate-scenario saat menjalankan CLI untuk demo pelanggaran."
    )


def _print_action_menu() -> None:
    print(
        "\nMenu layanan:\n"
        "1. Kondisi akademik\n"
        "2. Mata kuliah dan kelas yang tersedia\n"
        "3. Rencana studi semester\n"
        "4. Rencana studi hingga lulus\n"
        "5. Konsultasi karier dan peminatan\n"
        "6. Pemulihan akademik\n"
        "7. Simulasi perubahan rencana\n"
        "8. Pemeriksaan SKS\n"
        "9. Perbarui rencana studi\n"
        "0. Tulis pertanyaan sendiri\n"
        "q. Keluar"
    )


def _print_scenario_examples() -> None:
    print("Skenario CLI (menggunakan data sintetis):")
    for command, prompt in SCENARIO_COMMANDS.items():
        print(f"  {command:<15} {prompt}")
    print("  python main.py  Buat profil demo sementara, lalu ketik pertanyaan sendiri.")
    print("  /what-if IF201 ditunda  Analisis jika IF201 ditunda dari rencana.")
    print("  python main.py --student-id M002  Profil pemulihan akademik.")
    print("  python main.py --student-id M003 --academic-year 2026/2027 --term ganjil  Skenario reguler 21 SKS.")
    print("  python main.py --student-id M004  Target kelulusan semester 8.")
    print("  python main.py --student-id M005 --academic-year 2026/2027 --term ganjil  Preferensi jadwal.")
    print("  python main.py --student-id M006 --academic-year 2026/2027 --term ganjil  Konflik preferensi.")
    print("Skenario pelanggaran Validation Agent:")
    for scenario_id in VALIDATION_SCENARIOS:
        print(f"  python main.py --validate-scenario {scenario_id}")
    print(
        "M002 adalah profil demo pemulihan akademik; M003-M006 mencakup skenario "
        "reguler, target kelulusan, preferensi jadwal, dan konflik preferensi. "
        "Semua data dan aturan di folder data/ bersifat simulasi, bukan data resmi UNPAR."
    )


def _run_demo_validation_scenario(
    scenario_id: str, academic_year: str, term: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    from agents.profile_agent import analyze_profile
    from agents.validation_agent import validate_study_plan

    scenarios_path = DATA_DIR / "demo_validation_scenarios.json"
    with scenarios_path.open("r", encoding="utf-8") as file:
        scenarios_data = json.load(file)
    scenarios = scenarios_data.get("scenarios")
    if not isinstance(scenarios, list):
        raise ValueError("demo_validation_scenarios.json harus memiliki daftar scenarios.")

    scenario = next(
        (
            item
            for item in scenarios
            if isinstance(item, dict) and item.get("scenario_id") == scenario_id
        ),
        None,
    )
    if scenario is None:
        raise ValueError(f"Skenario validasi {scenario_id!r} tidak ditemukan.")
    if (
        scenario.get("academic_year") != academic_year
        or scenario.get("term") != term
    ):
        raise ValueError(
            f"Skenario {scenario_id} hanya tersedia untuk "
            f"{scenario.get('academic_year')} {scenario.get('term')}."
        )

    student_id = scenario.get("student_id")
    profile_result = analyze_profile(
        {
            "student_id": student_id,
            "target_academic_year": academic_year,
            "target_term": term,
        }
    )
    if profile_result["status"] != "success" or profile_result["data"] is None:
        raise ValueError(
            profile_result["message"] or "Profile Agent gagal memuat data demo."
        )

    validation_result = validate_study_plan(
        {
            "student_id": student_id,
            "profile": profile_result["data"],
            "plan": scenario["plan"],
            "target_academic_year": academic_year,
            "target_term": term,
        }
    )
    if validation_result["status"] != "success" or validation_result["data"] is None:
        raise ValueError(
            validation_result["message"] or "Validation Agent gagal memvalidasi demo."
        )
    return scenario, validation_result["data"]


def _prompt_target_period(
    academic_year: str | None, term: str | None
) -> tuple[str, str]:
    if academic_year is None:
        academic_year = input(
            "Tahun akademik target (kosong untuk nilai bawaan): "
        ).strip() or DEFAULT_TARGET_YEAR
    if term is None:
        while True:
            term = input(
                "Semester target (ganjil/genap/pendek, kosong untuk nilai bawaan): "
            ).strip().casefold() or DEFAULT_TARGET_TERM
            if term in {"ganjil", "genap", "pendek"}:
                break
            print("Pilih ganjil, genap, atau pendek.")
    return academic_year, term


def _run_chat(
    student_id: str,
    session_id: str,
    academic_year: str,
    term: str,
    data_dir: Path,
    advisor: Any,
    memory_dir: Path,
    log_path: Path,
) -> None:
    orchestrator = AcademicOrchestrator(
        advisor_agent=advisor,
        data_dir=data_dir,
        memory_dir=memory_dir,
        log_path=log_path,
    )
    print(
        "Academic Advisory siap. "
        f"Mahasiswa={student_id}, sesi={session_id}. "
        "Pilih menu, ketik pertanyaan sendiri, atau gunakan /help."
    )
    with use_data_dir(data_dir):
        while True:
            _print_action_menu()
            try:
                raw_message = input("Anda> ").strip()
            except EOFError:
                print()
                break
            if raw_message.casefold() in {"/bye", "/exit", "keluar", "q"}:
                break
            choice = raw_message
            if choice == "0":
                try:
                    raw_message = input("Pertanyaan Anda: ").strip()
                except EOFError:
                    print()
                    break
            elif choice == "7":
                try:
                    change = input(
                        "Perubahan rencana yang ingin disimulasikan: "
                    ).strip()
                except EOFError:
                    print()
                    break
                raw_message = f"Bagaimana jika {change}?" if change else ""
            elif choice in MENU_ACTIONS:
                raw_message = MENU_ACTIONS[choice]
            elif choice.isdigit():
                print("Nomor menu tidak tersedia.")
                continue
            if raw_message.casefold() in {"/bye", "/exit", "keluar", "q"}:
                break
            if not raw_message:
                continue

            message, action = _parse_cli_input(raw_message)
            if action == "help":
                _print_cli_help()
                continue
            if action == "examples":
                _print_scenario_examples()
                continue
            if action == "unknown":
                print("Perintah tidak dikenal. Ketik /help untuk melihat pilihan.")
                continue
            if message is None:
                continue

            result = orchestrator.handle_message(
                {
                    "student_id": student_id,
                    "session_id": session_id,
                    "user_message": message,
                    "target_academic_year": academic_year,
                    "target_term": term,
                }
            )
            if result["status"] != "success":
                print(f"Status> {result['status']}")
            print(f"Asisten> {result['data']['response']}")
            if result["data"]["agents_used"]:
                print(f"Agen> {', '.join(result['data']['agents_used'])}")
            if result["sources"]:
                print(f"Sumber> {', '.join(result['sources'])}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Academic Advisory CLI")
    parser.add_argument(
        "--student-id",
        default=None,
        help="Gunakan profil demo yang sudah ada; tanpa opsi ini profil sementara dibuat interaktif.",
    )
    parser.add_argument("--session-id", default=None)
    parser.add_argument("--academic-year", default=None)
    parser.add_argument("--term", choices=("ganjil", "genap", "pendek"), default=None)
    scenario_actions = parser.add_mutually_exclusive_group()
    scenario_actions.add_argument(
        "--examples",
        action="store_true",
        help="Tampilkan perintah untuk mencoba skenario akademik.",
    )
    scenario_actions.add_argument(
        "--validate-scenario",
        choices=VALIDATION_SCENARIOS,
        help="Jalankan skenario pelanggaran Validation Agent tanpa Ollama.",
    )
    parser.add_argument(
    #menggunakan opsi --mock-advisor untuk menggunakan fixture Advisor; hanya mendukung skenario what-if.
        "--mock-advisor",
        action="store_true",
        help="Gunakan fixture Advisor; hanya mendukung skenario what-if.",
    )
    args = parser.parse_args()
    if args.examples:
        _print_scenario_examples()
        return
    if args.validate_scenario:
        try:
            scenario, validation = _run_demo_validation_scenario(
                args.validate_scenario,
                args.academic_year or DEFAULT_TARGET_YEAR,
                args.term or DEFAULT_TARGET_TERM,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(f"Skenario: {scenario['scenario_id']} — {scenario['description']}")
        print(
            "Hasil validasi: "
            + ("lulus" if validation["is_valid"] else "terdapat pelanggaran")
        )
        for violation in validation["violations"]:
            print(f"- [{violation['code']}] {violation['message']}")
        print(
            "Catatan: data/aturan demo bersifat sintetis dan tidak membuktikan "
            "kepatuhan terhadap aturan resmi UNPAR."
        )
        return

    if args.mock_advisor and args.student_id != "M001":
        parser.error("--mock-advisor hanya dapat digunakan dengan --student-id M001.")

    advisor = None
    if args.mock_advisor:
        from stubs.agent_stubs import provide_advice

        advisor = provide_advice

    session_id = args.session_id or uuid.uuid4().hex[:12]
    if args.student_id:
        try:
            academic_year, term = _prompt_target_period(
                args.academic_year, args.term
            )
        except EOFError:
            print()
            return
        _run_chat(
            args.student_id,
            session_id,
            academic_year,
            term,
            DATA_DIR,
            advisor,
            Path(__file__).resolve().parent / "memory" / "sessions",
            Path(__file__).resolve().parent / "logs" / "agent_activity.jsonl",
        )
        return

    try:
        with tempfile.TemporaryDirectory(prefix="academic-advisory-cli-") as directory:
            temporary_root = Path(directory)
            temporary_data_dir = temporary_root / "data"
            student_id = create_temporary_student_data(
                DATA_DIR, temporary_data_dir, input
            )
            academic_year, term = _prompt_target_period(
                args.academic_year, args.term
            )
            _run_chat(
                student_id,
                session_id,
                academic_year,
                term,
                temporary_data_dir,
                advisor,
                temporary_root / "memory" / "sessions",
                temporary_root / "logs" / "agent_activity.jsonl",
            )
    except EOFError:
        print()
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
