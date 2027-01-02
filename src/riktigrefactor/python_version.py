"""Which version of Python a workspace is checked against: the caller says so, or the project names exactly one.

The option `python` wins over a setting saved in the project, and the setting over `requires-python` and its like. A
range, or nothing, is refused, since the tool parses and analyzes code as one version of Python does. Nothing above the
git repository of the workspace is looked at, and `setup.py` is only read, never run.
"""

from __future__ import annotations

import ast
import configparser
import itertools
import re
import warnings
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from riktigrefactor import syntax_trees
from riktigrefactor.enclosing_project import (
    check_is_a_whole_project,
    directories_up_to_the_repository,
)
from riktigrefactor.protocol import (
    PYTHON_OPTION,
    RefusalCodes,
    RefusalError,
    RequestMistakeError,
)
from riktigrefactor.setup_script import calls_of_setup
from riktigrefactor.source_files import files_of_the_program
from riktigrefactor.target_python import RUNNING_PYTHON
from riktigrefactor.toml_values import TomlError, read_toml
from riktigrefactor.version_specifiers import SpecifierError, minor_versions_allowed

OLDEST_VERSION = (3, 5)
RUNNING_VERSION = RUNNING_PYTHON.version
SETTINGS_FILE = "riktig.toml"
_PYPROJECT = "pyproject.toml"
_VERSION = re.compile(r"([0-9]{1,4})\.([0-9]{1,4})(?:\.[0-9]{1,4})?")


@dataclass(frozen=True)
class ChosenVersion:
    version: tuple[int, int]
    source: str
    """What chose it, such as `requires-python = "==3.8.*"` in pyproject.toml."""

    @property
    def name(self) -> str:
        return name_of(self.version)


@dataclass(frozen=True)
class _Statement:
    """What a file says about the version, as a setting of this tool or as a declaration for installers."""

    file: Path
    what: str
    text: str | None
    """None when it is there and cannot be read, such as a computed value."""
    allowed: tuple[tuple[int, int], ...]
    """Empty when the text is not understood."""

    @property
    def exact(self) -> tuple[int, int] | None:
        return self.allowed[0] if len(self.allowed) == 1 else None

    def describe(self, root: Path) -> str:
        where = _shown(self.file, root)
        if self.text is None:
            return f"{self.what} in {where}"
        return f'{self.what} = "{self.text}" in {where}'


@dataclass(frozen=True)
class _Statements:
    settings: tuple[_Statement, ...]
    declarations: tuple[_Statement, ...]


def name_of(version: tuple[int, int]) -> str:
    return f"{version[0]}.{version[1]}"


def parse_version(text: str) -> tuple[int, int] | None:
    match = _VERSION.fullmatch(text.strip())
    return (int(match.group(1)), int(match.group(2))) if match else None


def choose_version(workspace_root: str | Path, option: str | None) -> ChosenVersion:
    """Raises `RefusalError` when nothing chooses one version, and `RequestMistakeError` for a request to correct."""
    root = Path(workspace_root).resolve()
    if not root.is_dir():
        raise RequestMistakeError(
            f"The workspace directory {workspace_root} does not exist."
        )
    if option is not None:
        version = parse_version(option)
        if version is None:
            raise RequestMistakeError(
                f'{option!r} is not a version of Python; write "{PYTHON_OPTION}": "3.8" (--python 3.8).'
            )
        return ChosenVersion(version, "the option --python")
    try:
        return _version_that_the_project_names(root)
    except RefusalError:
        # The mistake to correct first. Nothing says yet which Python to ask.
        check_is_a_whole_project(root, RUNNING_PYTHON)
        raise


def _version_that_the_project_names(root: Path) -> ChosenVersion:
    directories = {root}
    directories.update(
        path.parent for path in files_of_the_program(root) if path.name in _READERS
    )
    cache: dict[Path, _Statements] = {}

    def statements_in(directory: Path) -> _Statements:
        if directory not in cache:
            cache[directory] = _statements_in(directory)
        return cache[directory]

    deciding = [
        _deciding_statements(directory, root, statements_in)
        for directory in sorted(directories, key=lambda d: (len(d.parts), str(d)))
    ]
    versions = {_one_version(statements) for statements in deciding}
    if len(versions) == 1 and None not in versions:
        first = deciding[0][0]
        return ChosenVersion(first.allowed[0], first.describe(root))
    raise _refusal(root, deciding)


def _deciding_statements(
    directory: Path, root: Path, statements_in: Callable[[Path], _Statements]
) -> tuple[_Statement, ...]:
    """The nearest settings for the directory, or without any, the nearest declarations; none when there are neither."""
    around = directories_around(directory, root)
    settings = (statements_in(place).settings for place in around)
    declarations = (statements_in(place).declarations for place in around)
    return next(filter(None, itertools.chain(settings, declarations)), ())


def directories_around(directory: Path, root: Path) -> list[Path]:
    """From the directory to the git repository of the workspace, the nearest first."""
    return [
        directory,
        *(
            parent
            for parent in directory.parents
            if parent == root or root in parent.parents
        ),
        *directories_up_to_the_repository(root),
    ]


def versions_declared(
    workspace_root: str | Path, file: str
) -> tuple[tuple[int, int], ...] | None:
    """Every version that the nearest project files accept for a file of the workspace, by what they declare for installers:
    None when they declare nothing, and empty when that cannot be read.
    """
    root = Path(workspace_root).resolve()
    declarations = (
        _statements_in(place).declarations
        for place in directories_around((root / file).parent, root)
    )
    nearest = next(filter(None, declarations), None)
    if nearest is None:
        return None
    if not all(statement.allowed for statement in nearest):
        return ()
    return tuple(sorted({one for statement in nearest for one in statement.allowed}))


def _one_version(statements: tuple[_Statement, ...]) -> tuple[int, int] | None:
    versions = {statement.exact for statement in statements}
    return versions.pop() if len(versions) == 1 else None


def _refusal(root: Path, deciding: list[tuple[_Statement, ...]]) -> RefusalError:
    statements = list(
        dict.fromkeys(statement for found in deciding for statement in found)
    )
    settings = [s for s in statements if s.what in _NAMES_OF_SETTINGS]
    bad_settings = [s for s in settings if s.exact is None]
    if bad_settings:
        bad = bad_settings[0]
        return RefusalError(
            RefusalCodes.PYTHON_VERSION_NEEDED,
            f"{bad.describe(root)} is not one version of Python.",
            suggestion=f'Write the version there as a string, such as python = "{name_of(RUNNING_VERSION)}".',
        )
    lowest, allowing = next(
        (
            (version, statement)
            for statement in statements
            if (2, 0) not in statement.allowed  # it has a lowest version
            for version in statement.allowed
            if version >= OLDEST_VERSION
        ),
        (None, None),
    )
    if statements:
        found = "; ".join(_what_it_says(statement, root) for statement in statements)
        if () in deciding:
            found += "; the rest of the workspace does not say"
    else:
        found = f"no {_PYPROJECT}, setup.cfg, or setup.py says which"
    message = (
        "riktig-py checks a change against one version of Python, and the project does not name one: "
        f"{found}."
    )
    if lowest is None or allowing is None:
        version = name_of(RUNNING_VERSION)
        lead = f"If the project runs on Python {version}, as riktig-py does now, set"
    else:
        version = name_of(lowest)
        whose = f"that {_shown(allowing.file, root)} allows"
        if lowest != allowing.allowed[0]:
            whose = "that riktig-py runs on"
        lead = f"To check against Python {version}, the lowest {whose}, set"
    suggestion = (
        f'{lead} the option "{PYTHON_OPTION}": "{version}" (--python {version}).'
    )
    if not settings:
        suggestion += f" {_how_to_save(root, version)}"
    return RefusalError(
        RefusalCodes.PYTHON_VERSION_NEEDED, message, suggestion=suggestion
    )


def _what_it_says(statement: _Statement, root: Path) -> str:
    described = statement.describe(root)
    if statement.exact is not None:
        return f"{described} means Python {name_of(statement.exact)}"
    if statement.allowed:
        return f"{described} allows several"
    return f"{described} cannot be read"


def _how_to_save(root: Path, version: str) -> str:
    if (root / _PYPROJECT).is_file():
        return f'To save it for the project, add to {root / _PYPROJECT}:\n[tool.riktig]\npython = "{version}"'
    return f'To save it for the project, create {root / SETTINGS_FILE} with:\npython = "{version}"'


def _shown(file: Path, root: Path) -> str:
    if root in file.parents:
        return file.relative_to(root).as_posix()
    return str(file)


# --------------------------------------------------------------------------------------------------------------------
# Reading the files
# --------------------------------------------------------------------------------------------------------------------


def _statements_in(directory: Path) -> _Statements:
    settings: list[_Statement] = []
    declarations: list[_Statement] = []
    for name, statements_of in _READERS.items():
        file = directory / name
        if not file.is_file():
            continue
        try:
            found = list(statements_of(file.read_bytes()))
        except OSError:
            found = [(_WHEN_NOT_READABLE[name], None)]
        for what, value in found:
            text = value if isinstance(value, str) else None
            if what in _NAMES_OF_SETTINGS:
                version = parse_version(text) if text is not None else None
                allowed = () if version is None else (version,)
                settings.append(_Statement(file, what, text, allowed))
            elif text is None or text.strip():
                declarations.append(_Statement(file, what, text, _minor_versions(text)))
    return _Statements(tuple(settings), tuple(declarations))


def _minor_versions(specifier: str | None) -> tuple[tuple[int, int], ...]:
    if specifier is None:
        return ()
    try:
        return minor_versions_allowed(specifier)
    except SpecifierError:
        return ()


_SETTING_IN_PYPROJECT = "[tool.riktig] python"
_SETTING_IN_ITS_OWN_FILE = "python"
_NAMES_OF_SETTINGS = {_SETTING_IN_PYPROJECT, _SETTING_IN_ITS_OWN_FILE}
_DYNAMIC_IN_PYPROJECT = "[project] dynamic"
_KEYS_OF_PYPROJECT = {
    _SETTING_IN_PYPROJECT: ("tool", "riktig", "python"),
    "requires-python": ("project", "requires-python"),
    "[tool.poetry.dependencies] python": ("tool", "poetry", "dependencies", "python"),
    "[tool.flit.metadata] requires-python": (
        "tool",
        "flit",
        "metadata",
        "requires-python",
    ),
    _DYNAMIC_IN_PYPROJECT: ("project", "dynamic"),
}


def _of_pyproject(content: bytes) -> Iterator[tuple[str, object]]:
    """`dynamic = ["requires-python"]` says that the build decides the versions, so they cannot be read."""
    for what, value in _values_in_toml(content, _KEYS_OF_PYPROJECT, "requires-python"):
        if what != _DYNAMIC_IN_PYPROJECT:
            yield what, value
        elif _may_list_the_versions(value, content):
            yield "requires-python", None


def _may_list_the_versions(dynamic: object, content: bytes) -> bool:
    """Where the list is not read, as before Python 3.11, the name in quotes anywhere counts."""
    if isinstance(dynamic, list):
        return "requires-python" in dynamic
    return b'"requires-python"' in content or b"'requires-python'" in content


def _of_settings_file(content: bytes) -> Iterator[tuple[str, object]]:
    keys = {_SETTING_IN_ITS_OWN_FILE: ("python",)}
    yield from _values_in_toml(content, keys, _SETTING_IN_ITS_OWN_FILE)


def _values_in_toml(
    content: bytes, keys: Mapping[str, tuple[str, ...]], when_not_toml: str
) -> Iterator[tuple[str, object]]:
    try:
        table = read_toml(content.decode("utf-8-sig"))
    except (TomlError, UnicodeDecodeError):
        yield when_not_toml, None
        return
    for what, path in keys.items():
        value: object = table
        for key in path:
            if not isinstance(value, dict):
                value = (
                    None  # not a table, or one that is not read and may hold the key
                )
                break
            if key not in value:
                value = {}
                break
            value = value[key]
        if value != {}:
            yield what, value


def _of_setup_cfg(content: bytes) -> Iterator[tuple[str, object]]:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(content.decode("utf-8-sig"))
    except (configparser.Error, UnicodeDecodeError):
        if b"python_requires" in content or b"python-requires" in content:
            yield "python_requires", None
        return
    for name in ("python_requires", "python-requires"):  # setuptools takes either
        if parser.has_option("options", name):
            yield "python_requires", parser.get("options", name)


def _of_setup_py(content: bytes) -> Iterator[tuple[str, object]]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = syntax_trees.parse(content.decode("utf-8-sig"))
            mentions = ast.dump(tree).count("python_requires")
            calls = calls_of_setup(tree)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        # MemoryError is for code that is nested too deeply.
        if b"python_requires" in content or b"**" in content:
            yield "python_requires", None
        return
    keywords = [keyword for call in calls or () for keyword in call.keywords]
    values = [k.value for k in keywords if k.arg == "python_requires"]
    may_be_set_out_of_sight = calls is None or any(k.arg is None for k in keywords)
    if mentions == 0 and not may_be_set_out_of_sight:
        return
    if (
        len(calls or ()) == len(values) == mentions == 1
        and not may_be_set_out_of_sight
        and isinstance(values[0], ast.Constant)
    ):
        yield "python_requires", values[0].value
    else:
        yield "python_requires", None


_WHEN_NOT_READABLE = {
    SETTINGS_FILE: _SETTING_IN_ITS_OWN_FILE,
    _PYPROJECT: "requires-python",
    "setup.py": "python_requires",
    "setup.cfg": "python_requires",
}
_READERS: dict[str, Callable[[bytes], Iterator[tuple[str, object]]]] = {
    SETTINGS_FILE: _of_settings_file,
    _PYPROJECT: _of_pyproject,
    "setup.py": _of_setup_py,
    "setup.cfg": _of_setup_cfg,
}
