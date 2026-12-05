"""A small line-oriented DSL for the functions in :mod:`file_manager`.

Language syntax
---------------

Each non-empty line contains exactly one command.  Arguments are separated by
spaces and paths containing spaces may be enclosed in double quotes::

    LIST "project documents"
    NAME "project documents/report final.txt"
    SIZE "project documents/report final.txt"
    RENAME_FILE "project documents/report final.txt" report.txt
    MKDIR archive
    RENAME_FOLDER archive old-reports
    MOVE report.txt "old-reports/report.txt"

Lines beginning with ``#`` are comments.  The executor does not add, delete,
or modify anything beyond what the file-manager functions themselves do.
"""

from __future__ import annotations

import argparse
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from file_manager import (
    create_folder,
    get_file_name,
    get_file_size,
    list_files,
    move_file,
    rename_file,
    rename_folder,
)


class DSLExecutionError(Exception):
    """An invalid DSL line or a file-manager failure with source context."""

    def __init__(self, line_number: int, line: str, message: str) -> None:
        self.line_number = line_number
        self.line = line
        super().__init__(f"Line {line_number}: {message}\n  {line}")


@dataclass(frozen=True)
class Command:
    """A parsed DSL command."""

    name: str
    arguments: tuple[str, ...]
    line_number: int
    source_line: str


CommandFunction = Callable[..., object]


# The argument counts intentionally mirror the file-manager function APIs.
COMMANDS: dict[str, tuple[CommandFunction, int]] = {
    "LIST": (list_files, 1),
    "NAME": (get_file_name, 1),
    "SIZE": (get_file_size, 1),
    "RENAME_FILE": (rename_file, 2),
    "MKDIR": (create_folder, 1),
    "RENAME_FOLDER": (rename_folder, 2),
    "MOVE": (move_file, 2),
}


def _tokens(line: str) -> list[str]:
    """Split a line while preserving backslashes in Windows paths."""
    lexer = shlex.shlex(line, posix=False)
    lexer.whitespace_split = True
    lexer.commenters = ""
    tokens = list(lexer)
    return [
        token[1:-1] if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'" else token
        for token in tokens
    ]


def parse_line(line: str, line_number: int = 1) -> Command | None:
    """Parse one line, returning ``None`` for blank lines and comments."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None

    try:
        parts = _tokens(stripped)
    except ValueError as error:
        raise DSLExecutionError(line_number, line, f"Invalid quoting: {error}") from error

    name = parts[0].upper()
    if name not in COMMANDS:
        available = ", ".join(COMMANDS)
        raise DSLExecutionError(line_number, line, f"Unknown command {parts[0]!r}. Use: {available}")

    expected = COMMANDS[name][1]
    actual = len(parts) - 1
    if actual != expected:
        raise DSLExecutionError(
            line_number,
            line,
            f"{name} expects {expected} argument(s), but received {actual}",
        )

    return Command(name, tuple(parts[1:]), line_number, line)


def execute_program(program: str) -> list[object]:
    """Execute a DSL program string and return results in command order.

    Results are the direct return values of the file-manager functions.  For
    example, ``LIST`` returns ``list[Path]``, ``SIZE`` returns ``int``, and
    rename/move/create commands return a ``Path``.
    """
    results: list[object] = []
    for line_number, line in enumerate(program.splitlines(), start=1):
        command = parse_line(line, line_number)
        if command is None:
            continue

        function = COMMANDS[command.name][0]
        try:
            results.append(function(*command.arguments))
        except Exception as error:
            raise DSLExecutionError(line_number, command.source_line, str(error)) from error
    return results


def execute_file(program_path: str | Path) -> list[object]:
    """Read and execute a DSL program file using UTF-8 encoding."""
    path = Path(program_path).expanduser()
    return execute_program(path.read_text(encoding="utf-8"))


def main() -> int:
    """Execute a DSL file and return a shell-friendly exit status."""
    parser = argparse.ArgumentParser(description="Execute a file-manager DSL program")
    parser.add_argument("program", type=Path, help="Path to a .fm program file")
    args = parser.parse_args()

    try:
        for result in execute_file(args.program):
            print(result)
    except DSLExecutionError as error:
        print(f"DSL error: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Could not read program file: {error}", file=sys.stderr)
        return 1

    return 0


__all__ = [
    "COMMANDS",
    "Command",
    "DSLExecutionError",
    "execute_file",
    "execute_program",
    "parse_line",
]


if __name__ == "__main__":
    raise SystemExit(main())
