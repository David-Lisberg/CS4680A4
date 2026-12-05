import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from file_manager_dsl import DSLExecutionError, execute_file, execute_program


class FileManagerDSLTests(unittest.TestCase):
    def test_program_executes_all_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "report final.txt"
            source.write_text("hello", encoding="utf-8")
            program = f'''\
# Inspect the starting file.
LIST "{root}"
NAME "{source}"
SIZE "{source}"
RENAME_FILE "{source}" renamed.txt
MKDIR "{root / "old folder"}"
RENAME_FOLDER "{root / "old folder"}" archive
MOVE "{root / "renamed.txt"}" "{root / "archive" / "renamed.txt"}"
'''

            results = execute_program(program)

            self.assertEqual(results[1], "report final.txt")
            self.assertEqual(results[2], 5)
            self.assertEqual(results[-1], root / "archive" / "renamed.txt")
            self.assertTrue((root / "archive" / "renamed.txt").is_file())

    def test_invalid_command_reports_line_number(self) -> None:
        with self.assertRaisesRegex(DSLExecutionError, r"Line 2: Unknown command"):
            execute_program("# comment\nDELETE something")

    def test_execute_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "folder"
            folder.mkdir()
            program_path = root / "program.fm"
            program_path.write_text(f'LIST "{folder}"\n', encoding="utf-8")

            self.assertEqual(execute_file(program_path), [[]])

    def test_cli_handles_invalid_command_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            program_path = Path(temporary) / "invalid.fm"
            program_path.write_text("LIST .\nDELETE something\n", encoding="utf-8")

            completed = subprocess.run(
                [sys.executable, "file_manager_dsl.py", str(program_path)],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(completed.returncode, 1)
            self.assertIn("DSL error: Line 2: Unknown command", completed.stderr)
            self.assertNotIn("Traceback", completed.stderr)


if __name__ == "__main__":
    unittest.main()
