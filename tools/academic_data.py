"""Shared JSON loading helpers for the academic-data agents."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
_DATA_DIR_OVERRIDE: ContextVar[Path | None] = ContextVar(
    "academic_advisory_data_dir", default=None
)


def current_data_dir() -> Path:
    """Return the active data directory, or the project's default data directory."""
    return _DATA_DIR_OVERRIDE.get() or DATA_DIR


@contextmanager
def use_data_dir(path: Path) -> Iterator[None]:
    """Temporarily route agent data reads to a session-specific directory."""
    token = _DATA_DIR_OVERRIDE.set(Path(path))
    try:
        yield
    finally:
        _DATA_DIR_OVERRIDE.reset(token)


def read_records(filename: str, collection: str) -> list[dict[str, Any]]:
    """Read a named list of JSON objects from the project's data directory."""
    path = current_data_dir() / filename
    with path.open("r", encoding="utf-8") as file:
        document = json.load(file)

    if not isinstance(document, dict):
        raise ValueError(f"{filename} harus berisi objek JSON.")

    records = document.get(collection)
    if not isinstance(records, list) or not all(
        isinstance(record, dict) for record in records
    ):
        raise ValueError(
            f"{filename} harus berisi daftar objek pada kunci '{collection}'."
        )
    return records
