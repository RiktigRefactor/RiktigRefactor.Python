"""The words of the files that Python, its standard library, and the packaging standards resolve object names from.

An installer writes a script for each entry point, as `pkg.cli:main` in `[project.scripts]` or `entry_points.txt`
says, and `logging.config` makes the objects that a logging configuration names. A file that mentions both a name and
the module that defines it (or the start of the module's dotted path) may name it. Of `pyproject.toml`, only the
standard entry point tables count; configuration of other tools is not read.
"""

from __future__ import annotations

import configparser
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from riktigrefactor.name_locations import words_in_text
from riktigrefactor.protocol import Location, Position
from riktigrefactor.source_files import build_files, without_suffix

if sys.version_info >= (3, 11):
    import tomllib

if TYPE_CHECKING:
    from riktigrefactor.workspace import SourceFile

_ENTRY_POINT_TABLES = ("scripts", "gui-scripts", "entry-points")


@dataclass(frozen=True)
class BuildFile:
    path: str
    text: str
    words: frozenset[str]

    def mentions(self, name: str, module: str) -> bool:
        """Both the name and the start of the module's dotted path, which every way of naming it spells."""
        return name in self.words and module.split(".", maxsplit=1)[0] in self.words

    def location_of(self, name: str) -> Location:
        pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
        line = next(
            (
                number
                for number, text in enumerate(self.text.splitlines(), 1)
                if pattern.search(text)
            ),
            1,
        )
        return Location(self.path, Position(line, 1), Position(line, 1))


def build_files_in(root: Path) -> list[BuildFile]:
    found = []
    for path in build_files(root):
        text = (root / path).read_text(
            encoding="utf-8", errors="replace"
        )  # one that cannot be read stops the tool
        words = _words_that_may_name_objects(path, text)
        if words:
            found.append(BuildFile(path, text, words))
    return found


_SECTIONS_OF_A_LOGGING_FILE_CONFIG = {"loggers", "handlers", "formatters"}
_KEYS_OF_A_LOGGING_DICT_CONFIG = {
    "handlers",
    "formatters",
    "filters",
    "loggers",
    "root",
}


def _words_that_may_name_objects(path: str, text: str) -> frozenset[str]:
    """A `.ini`, `.cfg`, or `.conf` file counts unless it is proven not to be a configuration that
    `logging.config.fileConfig` can read: it does not parse as one, or has none of its sections. A `.json`, `.yaml`,
    `.yml`, or `.toml` file counts unless it is proven not to be one for `logging.config.dictConfig`, which needs
    `version` and names objects only under its sections. Other data files of the application are not read: an
    application that takes names from them looks them up at run time.
    """
    name = path.rpartition("/")[2]
    if name == "pyproject.toml":
        return _words_of_entry_point_tables(text)
    words = words_in_text(text)
    suffix = name[name.rindex(".") :].lower() if "." in name else ""
    if suffix in (".ini", ".cfg", ".conf"):
        parser = configparser.ConfigParser()
        try:
            parser.read_string(text)
        except configparser.Error:
            return frozenset()  # fileConfig cannot read it either
        return (
            words
            if _SECTIONS_OF_A_LOGGING_FILE_CONFIG
            & {section.lower() for section in parser.sections()}
            else frozenset()
        )
    if suffix in (".json", ".yaml", ".yml", ".toml"):
        return (
            words
            if "version" in words and _KEYS_OF_A_LOGGING_DICT_CONFIG & words
            else frozenset()
        )
    return words


def _words_of_entry_point_tables(text: str) -> frozenset[str]:
    if sys.version_info < (3, 11):
        return words_that_entry_point_tables_may_hold(text)
    try:
        project = tomllib.loads(text).get("project", {})
    except tomllib.TOMLDecodeError:
        return frozenset()  # an installer cannot read it either
    return words_in_text(str([project.get(table) for table in _ENTRY_POINT_TABLES]))


def words_that_entry_point_tables_may_hold(text: str) -> frozenset[str]:
    """For Python 3.10, which cannot parse TOML: all words, except of what is surely not in an entry point table.

    That is the tables of tools, and the lines `key = ...` of `[project]` with another key. A string of several lines
    can hold what looks like either, so a file with one counts as a whole.
    """
    if '"""' in text or "'''" in text:
        return _words_with_escapes(text)
    kept = []
    header = ""
    for line in text.split("\n"):
        starts_a_table_or_a_part_of_an_array = line.lstrip().startswith("[")
        if starts_a_table_or_a_part_of_an_array:
            header = "".join(line.partition("#")[0].split())
        if header.startswith(("[tool.", "[[tool.", "[tool]")):
            continue
        key = _BARE_KEY.match(line)
        if header == "[project]" and key and key.group(1) not in _ENTRY_POINT_TABLES:
            continue
        kept.append(line)
    return _words_with_escapes("\n".join(kept))


def _words_with_escapes(text: str) -> frozenset[str]:
    return words_in_text(
        _ESCAPED_CHARACTER.sub(lambda m: _character(m.group(1) or m.group(2)), text)
    )


_ESCAPED_CHARACTER = re.compile(r"\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})")
_BARE_KEY = re.compile(r"\s*([\w-]+)\s*=")


def _character(hexadecimal: str) -> str:
    code = int(hexadecimal, 16)
    return chr(code) if code <= sys.maxunicode else ""


def module_spelling(file: SourceFile) -> str:
    """The module name of the file, or the dotted path of a script that has none."""
    return file.module_name or without_suffix(file.path).replace("/", ".")


def build_file_mentioning(
    files: list[BuildFile], name: str, module: str | None
) -> BuildFile | None:
    if module is None:
        return None
    return next((file for file in files if file.mentions(name, module)), None)
