"""The words of the build and task files of the workspace, which can name a module and an object in it in any syntax.

An installer writes a script for each entry point, as `pkg.cli:main` in `[project.scripts]` says; setuptools reads
`version = attr: pkg.VERSION`; task runners and `tox.ini` run commands such as `python -c "import pkg; pkg.run()"`.
Rather than knowing each syntax, the files are read as words: `pyproject.toml`, `setup.cfg`, `setup.py`, `tox.ini`,
and every file that one of them names after `file:`, whether or not it parses. A file that mentions both a name and the
module that defines it (or the start of the module's dotted path) may name it.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from riktigrefactor.protocol import Location, Position
from riktigrefactor.source_files import build_files, without_suffix

if TYPE_CHECKING:
    from riktigrefactor.workspace import SourceFile

_WORD = re.compile(r"[^\W\d]\w*")
_FILE_DIRECTIVE = re.compile(r"file:[ \t]*([^\n]+)")


@dataclass(frozen=True)
class BuildFile:
    path: str
    text: str
    words: frozenset[str]

    def mentions(self, name: str, module: str) -> bool:
        """Both the name and the start of the module's dotted path, which every way of naming it spells."""
        return name in self.words and module.split(".")[0] in self.words

    def location_of(self, name: str) -> Location:
        pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
        line = next((number for number, text in enumerate(self.text.splitlines(), 1) if pattern.search(text)), 1)
        return Location(self.path, Position(line, 1), Position(line, 1))


def build_files_in(root: Path) -> list[BuildFile]:
    found: dict[str, BuildFile] = {}
    pending = list(build_files(root))
    while pending:
        path = pending.pop()
        if path in found:
            continue
        if not (root / path).exists():
            continue  # a file that `file:` names and that is not there
        text = (root / path).read_text(encoding="utf-8", errors="replace")  # one that is there but cannot be read stops the tool
        found[path] = BuildFile(path, text, frozenset(_WORD.findall(text)))
        directory = path.rpartition("/")[0]
        for directive in _FILE_DIRECTIVE.findall(text):
            for referenced in directive.split(","):
                referenced = referenced.strip().strip("\"'")
                if referenced and ".." not in referenced:
                    pending.append(f"{directory}/{referenced}".lstrip("/"))
    return [found[path] for path in sorted(found)]


def module_spelling(file: "SourceFile") -> str:
    """The module name of the file, or the dotted path of a script that has none."""
    return file.module_name or without_suffix(file.path).replace("/", ".")


def build_file_mentioning(files: list[BuildFile], name: str, module: str | None) -> BuildFile | None:
    if module is None:
        return None
    return next((file for file in files if file.mentions(name, module)), None)
