"""The entry points that the build files of the workspace declare, which name a module and an object in it by text.

An installer writes a script for each one, which imports the module and calls the object, as `pkg.cli:main` does:
`[project.scripts]`, `[project.gui-scripts]` and `[project.entry-points.<group>]` in `pyproject.toml`, and their
`[tool.poetry]` forms; `[options.entry_points]` in `setup.cfg`; and an `entry_points` argument of `setup(...)` in
`setup.py` that is a literal. A build file that does not parse cannot be built, so it declares nothing.
"""

import ast
import configparser
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from riktigrefactor.protocol import Location, Position
from riktigrefactor.source_files import build_files


@dataclass(frozen=True)
class EntryPoint:
    module: str
    attributes: tuple[str, ...]
    """The dotted path after the colon, such as `("App", "run")` for `pkg.cli:App.run`."""
    location: Location

    def names_a_global(self, module: str | None, name: str) -> bool:
        return self.module == module and self.attributes[:1] == (name,)

    def names_an_attribute(self, name: str) -> bool:
        """Of an object that a global holds, such as `run` of `pkg.cli:App.run`."""
        return name in self.attributes[1:]

    @property
    def text(self) -> str:
        return f"{self.module}:{'.'.join(self.attributes)}" if self.attributes else self.module


def entry_points_in(root: Path) -> list[EntryPoint]:
    found: list[EntryPoint] = []
    for path in build_files(root):
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for value in _declared_values(path, text):
            entry = _parsed(path, text, value)
            if entry is not None:
                found.append(entry)
    return found


def _declared_values(path: str, text: str) -> Iterator[str]:
    name = path.rpartition("/")[2]
    if name == "pyproject.toml":
        yield from _values_in_pyproject(text)
    elif name == "setup.cfg":
        yield from _values_in_setup_cfg(text)
    else:
        yield from _values_in_setup_py(text)


def _values_in_pyproject(text: str) -> Iterator[str]:
    try:
        document = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return
    project = _table(document.get("project"))
    poetry = _table(_table(document.get("tool")).get("poetry"))
    tables = [project.get("scripts"), project.get("gui-scripts"), *_table(project.get("entry-points")).values()]
    tables += [poetry.get("scripts"), *_table(poetry.get("plugins")).values()]
    for table in tables:
        for value in _table(table).values():
            if isinstance(value, dict):  # poetry: {callable = "pkg.cli:main"} or {reference = ...}
                value = value.get("callable", value.get("reference"))
            if isinstance(value, str):
                yield value


def _table(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _values_in_setup_cfg(text: str) -> Iterator[str]:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except configparser.Error:
        return
    for section in ("options.entry_points", "entry_points"):
        if parser.has_section(section):
            for _, lines in parser.items(section):
                yield from _values_of_lines(lines)


def _values_of_lines(lines: str) -> Iterator[str]:
    for line in lines.splitlines():
        name, equals, value = line.partition("=")
        if equals and name.strip():
            yield value


def _values_in_setup_py(text: str) -> Iterator[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg == "entry_points":
                    yield from _values_of_literal(keyword.value)


def _values_of_literal(node: ast.expr) -> Iterator[str]:
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return
    groups: Iterable[object] = value.values() if isinstance(value, dict) else [value]
    for group in groups:
        for item in [group] if isinstance(group, str) else group if isinstance(group, (list, tuple)) else []:
            if isinstance(item, str):
                yield from _values_of_lines(item) if "=" in item else []


def _parsed(path: str, text: str, value: str) -> EntryPoint | None:
    """`module.path:object.path [extras]`, as the specification of entry points has it."""
    reference = value.partition("[")[0].strip()
    module, _, attributes = reference.partition(":")
    module, attributes = module.strip(), attributes.strip()
    if not module or not all(part.isidentifier() for part in module.split(".")):
        return None
    parts = tuple(attributes.split(".")) if attributes else ()
    if not all(part.isidentifier() for part in parts):
        return None
    line = next((number for number, text_line in enumerate(text.splitlines(), 1) if module in text_line), 1)
    location = Location(path, Position(line, 1), Position(line, 1))
    return EntryPoint(module, parts, location)
