"""The references that the build and task files of the workspace hold by text, which name a module and an object in it.

An installer writes a script for each entry point, which imports the module and calls the object, as `pkg.cli:main` does;
task runners such as those of `[tool.pdm.scripts]` and `[tool.poe.tasks]`, and `tox.ini`, do the same with their own keys.
Rather than knowing the tables of each tool, every string of `pyproject.toml`, `setup.cfg`, `tox.ini`, a file that
`setup.cfg` reads with `file:`, and every string literal of `setup.py` is read: each part of the form `module:path` or
`module.path` is a reference, which names the object when its module is a module of the workspace. A file that does not
parse cannot be built or run, so it declares nothing.
"""

import ast
import configparser
import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from riktigrefactor.protocol import Location, Position
from riktigrefactor.source_files import build_files

_REFERENCE = re.compile(r"(?<![\w.])[^\W\d]\w*(?:\.[^\W\d]\w*)*(?:[ \t]*:[ \t]*[^\W\d]\w*(?:\.[^\W\d]\w*)*)?")


@dataclass(frozen=True)
class EntryPoint:
    parts: tuple[str, ...]
    """The dotted names of the reference, such as `("pkg", "cli", "App", "run")` for `pkg.cli:App.run`."""
    colon: int | None
    """How many of the parts name the module, when a colon says so; otherwise the module can be any start of the path."""
    text: str
    location: Location

    def _splits(self) -> range:
        return range(self.colon, self.colon + 1) if self.colon is not None else range(1, len(self.parts))

    def modules(self) -> set[str]:
        return {".".join(self.parts[:split]) for split in self._splits()}

    def names_a_global(self, module: str | None, name: str) -> bool:
        return any(".".join(self.parts[:s]) == module and self.parts[s : s + 1] == (name,) for s in self._splits())

    def names_an_attribute(self, name: str) -> bool:
        """Of an object that a global holds, such as `run` of `pkg.cli:App.run`."""
        return any(name in self.parts[s + 1 :] for s in self._splits())


def entry_points_in(root: Path) -> list[EntryPoint]:
    found: dict[tuple[str, str], EntryPoint] = {}
    for path in build_files(root):
        for read_path, text, strings in _strings_of(root, path):
            for string in strings:
                for match in _REFERENCE.finditer(string):
                    entry = _parsed(read_path, text, match.group())
                    if entry is not None:
                        found.setdefault((read_path, entry.text), entry)
    return list(found.values())


def _read(root: Path, path: str) -> str | None:
    try:
        return (root / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _strings_of(root: Path, path: str) -> Iterator[tuple[str, str, list[str]]]:
    text = _read(root, path)
    if text is None:
        return
    name = path.rpartition("/")[2]
    if name == "pyproject.toml":
        try:
            yield path, text, list(_strings_in_toml(tomllib.loads(text)))
        except tomllib.TOMLDecodeError:
            return
    elif name.endswith((".cfg", ".ini")):
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(text)
        except configparser.Error:
            return
        values = [value for section in parser.sections() for _, value in parser.items(section, raw=True)]
        yield path, text, values
        directory = path.rpartition("/")[0]
        for value in values:
            if value.strip().startswith("file:"):
                for referenced in value.strip().removeprefix("file:").split(","):
                    referenced_path = f"{directory}/{referenced.strip()}".lstrip("/")
                    referenced_text = _read(root, referenced_path)
                    if referenced_text is not None:
                        yield referenced_path, referenced_text, [referenced_text]
    else:
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return
        yield path, text, [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]


def _strings_in_toml(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings_in_toml(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings_in_toml(item)


def _parsed(path: str, text: str, reference: str) -> EntryPoint | None:
    """`module.path:object.path`, as the specification of entry points has it, or a dotted path."""
    module, colon, attributes = reference.partition(":")
    module_parts = tuple(part.strip() for part in module.split("."))
    attribute_parts = tuple(part.strip() for part in attributes.split(".")) if colon else ()
    parts = module_parts + attribute_parts
    if not colon and len(parts) < 2:
        return None
    line = next((number for number, text_line in enumerate(text.splitlines(), 1) if module.strip() in text_line), 1)
    location = Location(path, Position(line, 1), Position(line, 1))
    written = f"{module.strip()}:{attributes.strip()}" if colon else module.strip()
    return EntryPoint(parts, len(module_parts) if colon else None, written, location)
