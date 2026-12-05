"""Terminal-based AI school-resource sorter.

The program recursively scans a library folder for text-oriented documents and
PDFs, asks Groq to group them by subject and chapter, and uses the file-manager
DSL to create folders and move the files after confirmation.
"""

from __future__ import annotations

import getpass
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from file_manager import get_file_name, get_file_size
from file_manager_dsl import DSLExecutionError, execute_program, parse_line


GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-20b"
MAX_PREVIEW_CHARS = 3000
MAX_SUMMARY_CHARS = 100_000

SUPPORTED_EXTENSIONS = {
    ".c", ".cfg", ".conf", ".cpp", ".css", ".csv", ".doc", ".docx",
    ".htm", ".html", ".ini", ".java", ".js", ".json", ".log", ".md",
    ".odt", ".pdf", ".py", ".rtf", ".tex", ".ts", ".tsv", ".txt",
    ".xml", ".yaml", ".yml",
}

DSL_SPECIFICATION = """The school-resource sorter DSL has one command per line.
Blank lines and lines beginning with # are ignored. Quote paths containing spaces.
Commands:
  MKDIR <absolute_folder_path>
  MOVE <absolute_source_file_path> <absolute_destination_file_path>
For this task, use only MKDIR and MOVE. Every path must stay inside the library
root. Create each folder before moving files. Preserve every file, never
overwrite an existing file, and return only DSL code, optionally inside a
```text code fence, with no explanation.

Required school folder layout:
  <library_root>/School/<Subject>/<Class>/<Chapter or Topic>/<file>
Use the actual subject name, such as Mathematics, Biology, History, English,
or Computer Science. Within a subject, use the course/class code when present,
such as CS4080, CS4200, or CS4680. Use Uncategorized when no class is known.
Use Chapter 1, Chapter 2, etc. when the chapter can be identified. If no chapter
can be identified, use Uncategorized inside the subject folder. Do not put all
assignments directly into one School folder. Always quote every Windows path,
especially paths containing spaces."""


class OrganizerError(Exception):
    """A user-facing error in the library-manager workflow."""


def supported_files(folder_path: str | Path) -> list[Path]:
    """Return supported document files recursively, sorted by relative path."""
    folder = Path(folder_path).expanduser().resolve()
    if not folder.is_dir():
        raise OrganizerError(f"Library folder does not exist: {folder}")
    return sorted(
        (
            path
            for path in folder.rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        ),
        key=lambda path: str(path.relative_to(folder)).lower(),
    )


def _strip_xml(text: str) -> str:
    """Extract readable text from simple XML document content."""
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _content_preview(file_path: Path) -> str:
    """Read a bounded content preview without requiring third-party packages."""
    suffix = file_path.suffix.lower()
    try:
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader  # type: ignore[import-not-found]

                text = "\n".join((page.extract_text() or "") for page in PdfReader(file_path).pages[:3])
                return text[:MAX_PREVIEW_CHARS].strip()
            except (ImportError, OSError, ValueError):
                return "[PDF content unavailable; use filename and metadata]"

        if suffix in {".docx", ".odt"}:
            xml_name = "word/document.xml" if suffix == ".docx" else "content.xml"
            with zipfile.ZipFile(file_path) as archive:
                return _strip_xml(archive.read(xml_name).decode("utf-8", errors="replace"))[:MAX_PREVIEW_CHARS]

        if suffix == ".doc":
            return "[Legacy .doc content unavailable; use filename and metadata]"

        return file_path.read_text(encoding="utf-8", errors="replace")[:MAX_PREVIEW_CHARS].strip()
    except (OSError, KeyError, zipfile.BadZipFile):
        return "[Content unavailable; use filename and metadata]"


def build_library_summary(folder_path: str | Path) -> str:
    """Build a JSON summary of supported library files and content previews."""
    folder = Path(folder_path).expanduser().resolve()
    files = supported_files(folder)
    records: list[dict[str, Any]] = []
    for file_path in files:
        stat = file_path.stat()
        records.append(
            {
                "name": get_file_name(file_path),
                "relative_path": str(file_path.relative_to(folder)),
                "absolute_path": str(file_path.resolve()),
                "extension": file_path.suffix.lower() or "[none]",
                "size_bytes": get_file_size(file_path),
                "modified_time": stat.st_mtime,
                "content_preview": _content_preview(file_path),
            }
        )

    summary = {
        "library_root": str(folder),
        "supported_file_count": len(records),
        "supported_extensions": sorted(SUPPORTED_EXTENSIONS),
        "files": records,
    }
    result = json.dumps(summary, indent=2)
    if len(result) > MAX_SUMMARY_CHARS:
        result = result[:MAX_SUMMARY_CHARS] + "\n[Summary truncated]"
    return result


def build_prompt(library_summary: str) -> str:
    """Build the subject-and-chapter prompt for the language model."""
    return (
        "You are organizing a student's assignments and school resources. "
        "Identify the subject for every supported file using its filename and "
        "content preview. Then identify a chapter number or topic whenever the "
        "evidence supports it. Do not use a generic School folder as the final "
        "destination: every file must be nested under both a subject and a "
        "chapter/topic folder. Within each subject, group files by their class "
        "code, such as CS4080, CS4200, or CS4680. Use Uncategorized for the "
        "class only when no class can be determined. Use another Uncategorized "
        "folder for the chapter/topic only when that cannot be determined. Keep "
        "related assignments together by subject, class, and chapter. Do not "
        "invent files or omit files.\n\n"
        "Return at least one MOVE for every file that is not already in the "
        "required layout; never return an empty response when files are present.\n\n"
        f"{DSL_SPECIFICATION}\n\n"
        f"Library summary:\n{library_summary}"
    )


def request_organization_program(library_summary: str, api_key: str) -> str:
    """Ask Groq for a library organization program."""
    if not api_key.strip():
        raise OrganizerError("GROQ_API_KEY is empty")

    payload = {
        "model": GROQ_MODEL,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": "Return only valid library-manager DSL code."},
            {"role": "user", "content": build_prompt(library_summary)},
        ],
    }
    request = urllib.request.Request(
        GROQ_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "FileManagerLibraryManager/1.0",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        if error.code == 403 and "1010" in detail:
            detail = (
                "Groq/Cloudflare blocked this HTTP client (error 1010). "
                "Try another network or contact Groq support. Original response: "
                + detail
            )
        raise OrganizerError(f"Groq API returned HTTP {error.code}: {detail}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise OrganizerError(f"Could not reach Groq: {error}") from error
    except json.JSONDecodeError as error:
        raise OrganizerError("Groq returned invalid JSON") from error

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise OrganizerError("Groq response did not contain a chat completion") from error
    return extract_dsl(str(content))


def extract_dsl(response_text: str) -> str:
    """Remove Markdown code fences, including escaped or explanatory wrappers."""
    text = response_text.strip().replace("\\`", "`")
    if "```" not in text:
        return text

    # Prefer the content between the first opening and next closing fence.
    pieces = text.split("```")
    if len(pieces) >= 3:
        fenced = pieces[1].strip()
        lines = fenced.splitlines()
        if lines and lines[0].strip().lower() in {"text", "fm", "file-manager"}:
            lines = lines[1:]
        return "\n".join(lines).strip()

    # Handle a truncated response that contains an opening fence only.
    lines = text.splitlines()
    if lines and lines[0].lstrip().startswith("```"):
        lines = lines[1:]
    return "\n".join(lines).strip()


def _infer_subject(file_path: Path, preview: str) -> str:
    """Infer a conservative subject label from a filename or text preview."""
    combined = f"{file_path.stem} {preview}".upper()
    course_code = re.search(r"(?<![A-Z0-9])([A-Z]{2,5}\s*\d{3,4})(?![A-Z0-9])", combined)
    if course_code and re.match(r"CS", course_code.group(1), re.IGNORECASE):
        return "Computer Science"

    subject_keywords = {
        "MATHEMATICS": ("MATH", "ALGEBRA", "CALCULUS", "GEOMETRY", "STATISTICS"),
        "BIOLOGY": ("BIOLOGY", "BIO", "CELL", "GENETICS"),
        "CHEMISTRY": ("CHEMISTRY", "CHEM", "MOLECULE", "REACTION"),
        "PHYSICS": ("PHYSICS", "FORCE", "MOTION", "NEWTON"),
        "HISTORY": ("HISTORY", "HIST", "CIVILIZATION", "WAR"),
        "ENGLISH": ("ENGLISH", "LITERATURE", "ESSAY", "SHAKESPEARE"),
        "COMPUTER SCIENCE": ("COMPUTER SCIENCE", "PROGRAMMING", "CODE", "ALGORITHM"),
    }
    for subject, keywords in subject_keywords.items():
        if any(keyword in combined for keyword in keywords):
            return subject
    return "Other"


def _infer_class(file_path: Path, preview: str) -> str:
    """Infer a course/class code such as CS4080 from a filename or preview."""
    combined = f"{file_path.stem} {preview}".upper()
    course_code = re.search(r"(?<![A-Z0-9])([A-Z]{2,5}\s*\d{3,4})(?![A-Z0-9])", combined)
    if course_code:
        return re.sub(r"\s+", "", course_code.group(1))
    return "Uncategorized"


def _infer_chapter(file_path: Path, preview: str) -> str:
    """Infer a chapter label when an explicit chapter marker is available."""
    combined = f"{file_path.stem} {preview}"
    match = re.search(r"\b(?:chapter|chap|ch)\s*[-_]?\s*(\d{1,3})\b", combined, re.IGNORECASE)
    return f"Chapter {match.group(1)}" if match else "Uncategorized"


def _quote_dsl_path(path: Path) -> str:
    """Quote a Windows path for the file-manager DSL."""
    return f'"{str(path).replace(chr(34), chr(92) + chr(34))}"'


def build_fallback_program(folder_path: str | Path) -> str:
    """Build a deterministic subject/chapter plan when the model returns empty."""
    base = Path(folder_path).expanduser().resolve()
    lines: list[str] = []
    folders: set[Path] = set()
    for file_path in supported_files(base):
        preview = _content_preview(file_path)
        subject = _infer_subject(file_path, preview)
        class_name = _infer_class(file_path, preview)
        chapter = _infer_chapter(file_path, preview)
        category_folder = base / "School" / subject / class_name / chapter
        destination = category_folder / file_path.name
        if file_path.resolve() == destination.resolve():
            continue
        if category_folder not in folders and not category_folder.is_dir():
            lines.append(f"MKDIR {_quote_dsl_path(category_folder)}")
            folders.add(category_folder)
        lines.append(f"MOVE {_quote_dsl_path(file_path)} {_quote_dsl_path(destination)}")
    return "\n".join(lines)


def repair_unquoted_paths(program: str, base_folder: str | Path) -> str:
    """Repair common model output that omits quotes around Windows paths."""
    base = Path(base_folder).expanduser().resolve()
    known_files = sorted(supported_files(base), key=lambda path: len(str(path)), reverse=True)
    repaired: list[str] = []

    for line_number, line in enumerate(program.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            repaired.append(line)
            continue

        command_name = stripped.split(maxsplit=1)[0].upper()
        try:
            parse_line(line, line_number)
            repaired.append(line)
            continue
        except DSLExecutionError:
            pass

        remainder = stripped[len(stripped.split(maxsplit=1)[0]):].strip()
        if command_name == "MKDIR" and remainder:
            repaired.append(f"MKDIR {_quote_dsl_path(Path(remainder))}")
            continue

        if command_name == "MOVE" and remainder:
            for source in known_files:
                source_text = str(source)
                if remainder.lower().startswith(source_text.lower()):
                    destination_text = remainder[len(source_text):].strip()
                    if destination_text:
                        if destination_text.startswith('"') and destination_text.endswith('"'):
                            destination_text = destination_text[1:-1]
                        repaired.append(
                            f"MOVE {_quote_dsl_path(source)} "
                            f"{_quote_dsl_path(Path(destination_text))}"
                        )
                        break
            else:
                repaired.append(line)
            continue

        repaired.append(line)

    return "\n".join(repaired)


def remove_existing_category_creates(program: str) -> str:
    """Remove redundant MKDIR commands for folders that already exist."""
    kept_lines: list[str] = []
    for line_number, line in enumerate(program.splitlines(), start=1):
        try:
            command = parse_line(line, line_number)
        except DSLExecutionError as error:
            raise OrganizerError(f"Generated DSL is invalid: {error}") from error
        if command is not None and command.name == "MKDIR" and Path(command.arguments[0]).is_dir():
            continue
        kept_lines.append(line)
    return "\n".join(kept_lines)


def prepare_library_program(program: str, base_folder: str | Path) -> str:
    """Repair, normalize, and validate a generated library program."""
    repaired = repair_unquoted_paths(program, base_folder)
    normalized = remove_existing_category_creates(repaired)
    validate_library_program(normalized, base_folder)
    return normalized


def validate_library_program(program: str, base_folder: str | Path) -> None:
    """Validate generated commands, scope, sources, and destination collisions."""
    base = Path(base_folder).expanduser().resolve()
    known_files = {path.resolve() for path in supported_files(base)}
    destinations: set[Path] = set()

    for line_number, line in enumerate(program.splitlines(), start=1):
        try:
            command = parse_line(line, line_number)
        except DSLExecutionError as error:
            raise OrganizerError(f"Generated DSL is invalid: {error}") from error
        if command is None:
            continue
        if command.name not in {"MKDIR", "MOVE"}:
            raise OrganizerError(f"Line {line_number}: only MKDIR and MOVE are allowed")

        path_arguments = command.arguments if command.name == "MOVE" else command.arguments[:1]
        resolved: list[Path] = []
        for argument in path_arguments:
            candidate = Path(argument).expanduser()
            if not candidate.is_absolute():
                raise OrganizerError(f"Line {line_number}: path must be absolute: {argument}")
            candidate = candidate.resolve(strict=False)
            try:
                candidate.relative_to(base)
            except ValueError as error:
                raise OrganizerError(
                    f"Line {line_number}: path is outside the library root: {argument}"
                ) from error
            resolved.append(candidate)

        if command.name == "MOVE":
            source, destination = resolved
            if source not in known_files:
                raise OrganizerError(f"Line {line_number}: source is not a supported library file: {source}")
            if source == destination:
                raise OrganizerError(f"Line {line_number}: source and destination are identical")
            if destination in destinations or destination.exists():
                raise OrganizerError(f"Line {line_number}: destination already exists: {destination}")
            destinations.add(destination)


def organize_library(folder_path: str | Path, api_key: str, confirm: bool = True) -> list[object]:
    """Scan, categorize, preview, confirm, and execute a library plan."""
    base = Path(folder_path).expanduser().resolve()
    summary = build_library_summary(base)
    if '"supported_file_count": 0' in summary:
        print("No supported text documents or PDFs were found.")
        return []

    program = request_organization_program(summary, api_key)
    use_fallback = False
    if not program.strip():
        print("Groq returned an empty plan; using filename/content fallback categorization.")
        use_fallback = True
    else:
        try:
            program = prepare_library_program(program, base)
        except OrganizerError as error:
            print(
                "Groq returned an unusable plan; using filename/content fallback "
                f"categorization. Details: {error}"
            )
            use_fallback = True

    if use_fallback:
        program = prepare_library_program(build_fallback_program(base), base)
    print("\nGenerated library organization plan:\n")
    print(program or "(empty plan)")
    if confirm and input("\nCreate category folders and move files? [y/N]: ").strip().lower() not in {"y", "yes"}:
        print("No changes made.")
        return []

    try:
        return execute_program(program)
    except DSLExecutionError as error:
        raise OrganizerError(f"Generated DSL failed: {error}") from error


def main() -> int:
    """Run the interactive library manager."""
    try:
        folder_input = input("Library folder to organize: ").strip()
        if not folder_input:
            raise OrganizerError("A library folder is required")

        api_key = os.environ.get("GROQ_API_KEY", "")
        if not api_key:
            api_key = getpass.getpass("GROQ_API_KEY (input hidden): ").strip()
            os.environ["GROQ_API_KEY"] = api_key

        results = organize_library(folder_input, api_key)
        if results:
            print("\nExecution results:")
            for result in results:
                print(result)
        return 0
    except (OrganizerError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled. No changes made.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
