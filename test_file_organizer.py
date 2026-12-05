import tempfile
import unittest
import os
from pathlib import Path

from file_organizer import (
    build_fallback_program,
    build_library_summary,
    build_prompt,
    extract_dsl,
    repair_unquoted_paths,
    supported_files,
    validate_library_program,
)


class FileOrganizerTests(unittest.TestCase):
    def test_summary_scans_nested_supported_documents(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            nested = root / "nested"
            nested.mkdir()
            (root / "book.txt").write_text("A book about history", encoding="utf-8")
            (nested / "notes.pdf").write_bytes(b"not real PDF content")
            (root / "image.png").write_bytes(b"ignored")

            summary = build_library_summary(root)

            self.assertEqual(len(supported_files(root)), 2)
            self.assertIn('"supported_file_count": 2', summary)
            self.assertIn('"name": "book.txt"', summary)
            self.assertIn('"name": "notes.pdf"', summary)
            self.assertNotIn("image.png", summary)
            self.assertIn("A book about history", summary)

    def test_extract_dsl_code_fence(self) -> None:
        self.assertEqual(extract_dsl("```text\nMKDIR archive\n```"), "MKDIR archive")
        self.assertEqual(
            extract_dsl("Here is the plan:\n\\`\\`\\`text\nMKDIR archive\n\\`\\`\\`"),
            "MKDIR archive",
        )

    def test_prompt_requires_subject_and_chapter_structure(self) -> None:
        prompt = build_prompt('{"files": []}')
        self.assertIn("School/<Subject>/<Class>/<Chapter or Topic>", prompt)
        self.assertIn("Uncategorized", prompt)
        self.assertIn("Do not use a generic School folder", prompt)

    def test_fallback_groups_course_codes_and_scanned_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "CS4080_HW12.pdf").write_bytes(b"pdf")
            (root / "Scanned_20261201.pdf").write_bytes(b"pdf")

            program = build_fallback_program(root)

            self.assertIn(
                f"School{os.sep}Computer Science{os.sep}CS4080{os.sep}Uncategorized",
                program,
            )
            self.assertIn(
                f"School{os.sep}Other{os.sep}Uncategorized{os.sep}Uncategorized",
                program,
            )

    def test_repair_quotes_mkdir_path_with_spaces(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            program = f"MKDIR {root / 'Computer Science'}"
            repaired = repair_unquoted_paths(program, root)
            self.assertEqual(repaired, f'MKDIR "{root / "Computer Science"}"')

    def test_validation_accepts_safe_move_and_rejects_unsafe_plans(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "book.txt"
            source.write_text("book", encoding="utf-8")
            destination = root / "Books" / "book.txt"
            program = f'MKDIR "{destination.parent}"\nMOVE "{source}" "{destination}"'

            validate_library_program(program, root)

            with self.assertRaisesRegex(Exception, "only MKDIR and MOVE"):
                validate_library_program("RENAME_FILE x y", root)
            with self.assertRaisesRegex(Exception, "outside the library root"):
                validate_library_program(f'MKDIR "{root.parent / "outside"}"', root)


if __name__ == "__main__":
    unittest.main()
