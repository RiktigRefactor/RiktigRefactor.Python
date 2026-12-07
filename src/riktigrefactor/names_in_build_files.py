"""The words of the build and task files of the workspace, which can name a module and an object in it in any syntax.

An installer writes a script for each entry point, as `pkg.cli:main` in `[project.scripts]` says; setuptools reads
`version = attr: pkg.VERSION`; task runners and `tox.ini` run commands such as `python -c "import pkg; pkg.run()"`.
Rather than knowing each syntax, the files are read as words: `pyproject.toml`, `setup.cfg`, `setup.py`, `tox.ini`,
and every file that one of them names after `file:`, whether or not it parses; so are `entry_points.txt`, pytest's
configuration, scripts and makefiles that run commands, and files that may configure logging (see
`source_files.is_read_for_names` and `_may_name_objects`). A file that mentions both a name and the
module that defines it (or the start of the module's dotted path) may name it.
"""

import configparser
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
    named_by_directives: set[str] = set()
    pending = list(build_files(root))
    while pending:
        path = pending.pop()
        if path in found:
            continue
        if not (root / path).exists():
            continue  # a file that `file:` names and that is not there
        text = (root / path).read_text(encoding="utf-8", errors="replace")  # one that is there but cannot be read stops the tool
        words = frozenset(_WORD.findall(text))
        if path not in named_by_directives and not _may_name_objects(path, text, words):
            continue
        found[path] = BuildFile(path, text, words)
        directory = path.rpartition("/")[0]
        for directive in _FILE_DIRECTIVE.findall(text):
            for referenced in directive.split(","):
                referenced = referenced.strip().strip("\"'")
                if referenced and ".." not in referenced:
                    pending.append(f"{directory}/{referenced}".lstrip("/"))
                    named_by_directives.add(pending[-1])
    return [found[path] for path in sorted(found)]


_FILES_ALWAYS_READ = {"pyproject.toml", "setup.cfg", "tox.ini", "tox.toml", "pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml"}
_SECTIONS_OF_A_LOGGING_FILE_CONFIG = {"loggers", "handlers", "formatters"}
_KEYS_OF_A_LOGGING_DICT_CONFIG = {"handlers", "formatters", "filters", "loggers", "root"}


def _may_name_objects(path: str, text: str, words: frozenset[str]) -> bool:
    """Whether the file is one that some tool resolves names from. A `.ini`, `.cfg`, or `.conf` file counts unless it is
    proven not to be a configuration that `logging.config.fileConfig` can read: it does not parse as one, or has none of
    its sections. A `.json`, `.yaml`, `.yml`, or `.toml` file counts unless it is proven not to be one for
    `logging.config.dictConfig`, which needs `version` and names objects only under its sections. Other data files of
    the application are not read: an application that takes names from them looks them up at run time."""
    name = path.rpartition("/")[2]
    suffix = name[name.rindex(".") :].lower() if "." in name else ""
    if name in _FILES_ALWAYS_READ:
        return True
    if suffix in (".ini", ".cfg", ".conf"):
        parser = configparser.ConfigParser()
        try:
            parser.read_string(text)
        except configparser.Error:
            return False  # fileConfig cannot read it either
        return bool(_SECTIONS_OF_A_LOGGING_FILE_CONFIG & {section.lower() for section in parser.sections()})
    if suffix in (".json", ".yaml", ".yml", ".toml"):
        return "version" in words and bool(_KEYS_OF_A_LOGGING_DICT_CONFIG & words)
    return True


def module_spelling(file: "SourceFile") -> str:
    """The module name of the file, or the dotted path of a script that has none."""
    return file.module_name or without_suffix(file.path).replace("/", ".")


def build_file_mentioning(files: list[BuildFile], name: str, module: str | None) -> BuildFile | None:
    if module is None:
        return None
    return next((file for file in files if file.mentions(name, module)), None)
