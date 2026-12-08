"""CLI entry point for the academic advisory system."""

import argparse
import uuid

from agents.orchestrator_agent import AcademicOrchestrator


def main() -> None:
    parser = argparse.ArgumentParser(description="Academic Advisory CLI")
    parser.add_argument("--student-id", default="M001")
    parser.add_argument("--session-id", default=None)
    parser.add_argument("--academic-year", default="2026/2027")
    parser.add_argument("--term", choices=("ganjil", "genap", "pendek"), default="genap")
    parser.add_argument(
        "--mock-advisor",
        action="store_true",
        help="Gunakan fixture Advisor; hanya mendukung skenario what-if.",
    )
    args = parser.parse_args()

    advisor = None
    if args.mock_advisor:
        from stubs.agent_stubs import provide_advice

        advisor = provide_advice

    orchestrator = AcademicOrchestrator(advisor_agent=advisor)
    session_id = args.session_id or uuid.uuid4().hex[:12]
    print(
        "Academic Advisory siap. "
        f"Mahasiswa={args.student_id}, sesi={session_id}. Ketik /bye untuk keluar."
    )
    while True:
        try:
            message = input("Anda> ").strip()
        except EOFError:
            print()
            break
        if message.casefold() in {"/bye", "/exit", "keluar"}:
            break
        if not message:
            continue

        result = orchestrator.handle_message(
            {
                "student_id": args.student_id,
                "session_id": session_id,
                "user_message": message,
                "target_academic_year": args.academic_year,
                "target_term": args.term,
            }
        )
        print(f"Asisten> {result['data']['response']}")
        if result["sources"]:
            print(f"Sumber> {', '.join(result['sources'])}")


if __name__ == "__main__":
    main()
