# Python File Manager

`file_manager.py` provides one function for each requested operation:

```python
from file_manager import (
    list_files, get_file_name, get_file_size, rename_file,
    create_folder, rename_folder, move_file,
)

files = list_files("documents")       # list[Path], direct files only
name = get_file_name(files[0])        # str, including extension
size = get_file_size(files[0])        # int, bytes
new_file = rename_file(files[0], "report.txt")
new_folder = create_folder("archive")
renamed_folder = rename_folder("archive", "old-reports")
moved_file = move_file(new_file, "old-reports/report.txt")
```

`move_file` accepts either an existing destination folder or a complete
destination file path.  Missing paths and invalid path types raise standard
Python exceptions such as `FileNotFoundError`, `NotADirectoryError`, and
`ValueError`.

Run the manual test script with:

```text
python test_file_manager.py
```

The script prints the result of every function call and keeps the generated
test folder inside the project directory so you can inspect it afterward.

## File-manager DSL

`file_manager_dsl.py` provides a concise language with one command per line.
The commands map directly to the file-manager functions:

| DSL command | Function | Arguments |
| --- | --- | --- |
| `LIST` | `list_files` | folder path |
| `NAME` | `get_file_name` | file path |
| `SIZE` | `get_file_size` | file path |
| `RENAME_FILE` | `rename_file` | file path, new name |
| `MKDIR` | `create_folder` | folder path |
| `RENAME_FOLDER` | `rename_folder` | folder path, new name |
| `MOVE` | `move_file` | source path, destination path |

Blank lines and lines beginning with `#` are ignored. Use quotes around paths
that contain spaces. For example:

```text
LIST "project documents"
SIZE "project documents/report final.txt"
RENAME_FILE "project documents/report final.txt" report.txt
MKDIR archive
MOVE report.txt "archive/report.txt"
```

Execute a program from Python:

```python
from file_manager_dsl import execute_file, execute_program

results = execute_file("example.fm")
# Or: results = execute_program('LIST "documents"')
```

You can also execute a program directly from the command line:

```text
python file_manager_dsl.py example.fm
```

Results are returned in command order. Invalid commands, argument counts, and
file-manager failures raise `DSLExecutionError` with the source line number
when called from Python. When run from the command line, the executor catches
the error, prints a readable message, and exits with status `1` instead of
showing a traceback.
Run the DSL tests with:

```text
python -m unittest -v test_file_manager_dsl.py
```

## AI school-resource sorter

`file_organizer.py` is specialized for school resources. It asks for a library
folder, recursively finds common text/document files and PDFs, extracts bounded
text previews when possible, and requests a subject and chapter/topic for every
assignment from Groq's `openai/gpt-oss-20b`.

The target layout is:

```text
School/<Subject>/<Class>/<Chapter or Topic>/<file>
```

For example, a computer science assignment for CS4080 identified as Chapter 3
is placed in `School/Computer Science/CS4080/Chapter 3/assignment.pdf`.
Files without enough class or chapter evidence use `Uncategorized` at the
corresponding level.

Set the API key in the current terminal session before running it. In
PowerShell, use:

```powershell
$env:GROQ_API_KEY = "your-groq-api-key"
python file_organizer.py
```

If the environment variable is missing, the program securely prompts for it.
The key is not stored in the source code. The sorter only permits generated
`MKDIR` and `MOVE` commands, rejects paths outside the library root, refuses
existing destination collisions, and asks for confirmation before making any
changes.

Run the library-manager tests with:

```text
python -m unittest -v test_file_organizer.py
```
