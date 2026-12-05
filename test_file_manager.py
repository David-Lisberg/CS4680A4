"""Manually review the results of each file-manager function.

Run with:

    python test_file_manager.py

The generated folder is intentionally kept so its contents can be inspected
after the script finishes.
"""

import tempfile
from pathlib import Path

from file_manager import (
    create_folder,
    get_file_name,
    get_file_size,
    list_files,
    move_file,
    rename_file,
    rename_folder,
)


def show(label: str, value: object) -> None:
    """Print one clearly labeled result."""
    print(f"{label}: {value}")


def main() -> None:
    # Create a unique test folder inside the project and keep it afterward.
    root = Path(tempfile.mkdtemp(prefix="manual_file_manager_", dir=Path.cwd()))
    source_file = root / "source.txt"
    source_file.write_text("hello file manager", encoding="utf-8")

    print(f"Test workspace: {root}")
    print("-" * 60)

    show("1. Files in the folder", list_files(root))
    show("2. File name", get_file_name(source_file))
    show("3. File size in bytes", get_file_size(source_file))

    renamed_file = rename_file(source_file, "renamed.txt")
    show("4. Renamed file", renamed_file)

    new_folder = create_folder(root / "old-folder")
    show("5. Created folder", new_folder)

    renamed_folder = rename_folder(new_folder, "new-folder")
    show("6. Renamed folder", renamed_folder)

    moved_file = move_file(renamed_file, renamed_folder)
    show("7. Moved file", moved_file)

    print("-" * 60)
    show("Final files in the root folder", list_files(root))
    show("Files in the renamed folder", list_files(renamed_folder))
    print(f"Inspect this folder manually: {root}")


if __name__ == "__main__":
    main()
