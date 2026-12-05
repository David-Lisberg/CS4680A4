"""Basic file and folder management helpers.

Each public function performs one file-management task and returns the
resulting path or value.  Paths may be strings or :class:`pathlib.Path`
instances.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Union


PathLike = Union[str, Path]


def _path(value: PathLike) -> Path:
    """Convert a user-supplied path to a ``Path``."""
    return Path(value).expanduser()


def _require_directory(folder_path: PathLike) -> Path:
    """Return ``folder_path`` if it exists and is a directory."""
    folder = _path(folder_path)
    if not folder.is_dir():
        raise NotADirectoryError(f"Folder does not exist: {folder}")
    return folder


def _require_file(file_path: PathLike) -> Path:
    """Return ``file_path`` if it exists and is a regular file."""
    file = _path(file_path)
    if not file.is_file():
        raise FileNotFoundError(f"File does not exist: {file}")
    return file


def list_files(folder_path: PathLike) -> list[Path]:
    """List the files directly inside ``folder_path``.

    Subfolders are not traversed.  The returned paths are sorted by name.
    """
    folder = _require_directory(folder_path)
    return sorted((item for item in folder.iterdir() if item.is_file()), key=lambda p: p.name)


def get_file_name(file_path: PathLike) -> str:
    """Return the file name, including its extension, for ``file_path``."""
    return _require_file(file_path).name


def get_file_size(file_path: PathLike) -> int:
    """Return the file size in bytes for ``file_path``."""
    return _require_file(file_path).stat().st_size


def rename_file(file_path: PathLike, new_name: str) -> Path:
    """Rename a file within its current folder and return its new path."""
    file = _require_file(file_path)
    if not new_name or Path(new_name).name != new_name:
        raise ValueError("new_name must be a non-empty file name, not a path")
    return file.rename(file.with_name(new_name))


def create_folder(folder_path: PathLike) -> Path:
    """Create a folder, including missing parents, and return its path."""
    folder = _path(folder_path)
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def rename_folder(folder_path: PathLike, new_name: str) -> Path:
    """Rename a folder within its current parent and return its new path."""
    folder = _require_directory(folder_path)
    if not new_name or Path(new_name).name != new_name:
        raise ValueError("new_name must be a non-empty folder name, not a path")
    return folder.rename(folder.with_name(new_name))


def move_file(source_path: PathLike, destination_path: PathLike) -> Path:
    """Move a file to ``destination_path`` and return its final path.

    If ``destination_path`` is an existing directory, the file is moved into
    that directory using its current name.  Otherwise it is treated as the
    complete destination file path.  The destination's parent must already
    exist.
    """
    source = _require_file(source_path)
    destination = _path(destination_path)
    final_path = destination / source.name if destination.is_dir() else destination
    if not final_path.parent.is_dir():
        raise NotADirectoryError(f"Destination folder does not exist: {final_path.parent}")
    shutil.move(str(source), str(final_path))
    return final_path


__all__ = [
    "create_folder",
    "get_file_name",
    "get_file_size",
    "list_files",
    "move_file",
    "rename_file",
    "rename_folder",
]
