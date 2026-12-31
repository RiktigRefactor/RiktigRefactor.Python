"""Whether a project declares that it always has a package when it runs, by the `dependencies` of `[project]` in its
`pyproject.toml`. What is installed says nothing: a type checker or another tool may have brought it.
"""

from __future__ import annotations

import operator
import re
from pathlib import Path

from riktigrefactor.python_version import directories_around, versions_declared
from riktigrefactor.toml_values import TomlError, read_toml

_PYPROJECT = "pyproject.toml"
_FILES_THAT_DECLARE_DEPENDENCIES = (_PYPROJECT, "setup.cfg", "setup.py")
_REQUIREMENT = re.compile(
    r"\s*(?P<name>[A-Za-z0-9][\w.-]*)\s*(?P<clauses>[^;\[\]()@]*?)\s*(?:;\s*(?P<marker>.*?)\s*)?"
)
_CLAUSE = re.compile(r"\s*(===|==|~=|!=|>=|<=|>|<)\s*(\d+(?:\.\d+)*)(?:\.\*)?\s*")
_CLAUSES_WITH_A_LOWEST_VERSION = {"===", "==", "~=", ">=", ">"}
_MARKER_OF_VERSIONS = re.compile(
    r"""python_version\s*(<=|>=|==|!=|<|>)\s*(["'])(\d+)\.(\d+)\2"""
)
_COMPARISONS = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.ge,
    ">": operator.gt,
}


def is_always_installed(
    workspace_root: str | Path,
    file: str,
    package: str,
    lowest: tuple[int, ...],
    python: tuple[int, int] | None = None,
) -> bool:
    """Whether the project of the file certainly requires the package, in this version or a later one, on the given Python,
    or else on every one that it accepts. An extra or a group of dependencies does not count.
    """
    root = Path(workspace_root).resolve()
    versions = (versions_declared(root, file) or ()) if python is None else (python,)
    return any(
        _certainly_requires(text, package, lowest, versions)
        for text in _dependencies((root / file).parent, root)
    )


def _dependencies(directory: Path, root: Path) -> list[str]:
    """Those of the nearest project; none where they are not all plain text."""
    for place in directories_around(directory, root):
        if not any((place / n).is_file() for n in _FILES_THAT_DECLARE_DEPENDENCIES):
            continue
        project = _table_of_the_project(place / _PYPROJECT)
        if project is None and not _has_other_files(place):
            continue  # it only holds settings of tools
        found = (project or {}).get("dependencies")
        dynamic = (project or {}).get("dynamic", [])
        if (
            isinstance(found, list)
            and all(isinstance(text, str) for text in found)
            and isinstance(dynamic, list)
            and "dependencies" not in dynamic
        ):
            return found
        return []
    return []


def _has_other_files(place: Path) -> bool:
    return any(
        (place / name).is_file()
        for name in _FILES_THAT_DECLARE_DEPENDENCIES
        if name != _PYPROJECT
    )


def _table_of_the_project(pyproject: Path) -> dict[str, object] | None:
    """An empty one where the file cannot be read."""
    if not pyproject.is_file():
        return None
    try:
        project = read_toml(pyproject.read_bytes().decode("utf-8-sig")).get("project")
    except (OSError, UnicodeDecodeError, TomlError):
        return {}
    if project is None:
        return None
    return project if isinstance(project, dict) else {}


def _certainly_requires(
    text: str,
    package: str,
    lowest: tuple[int, ...],
    versions_of_python: tuple[tuple[int, int], ...],
) -> bool:
    requirement = _REQUIREMENT.fullmatch(text)
    if requirement is None or _normalized(requirement.group("name")) != package:
        return False
    clauses = [
        _CLAUSE.fullmatch(clause) for clause in requirement.group("clauses").split(",")
    ]
    has_a_lowest_version = all(clauses) and any(
        clause.group(1) in _CLAUSES_WITH_A_LOWEST_VERSION
        and tuple(int(part) for part in clause.group(2).split(".")) >= lowest
        for clause in clauses
        if clause is not None
    )
    return has_a_lowest_version and _always_applies(
        requirement.group("marker"), versions_of_python
    )


def _always_applies(
    marker: str | None, versions_of_python: tuple[tuple[int, int], ...]
) -> bool:
    if marker is None:
        return True
    match = _MARKER_OF_VERSIONS.fullmatch(marker)
    if match is None or not versions_of_python:
        return False
    compare = _COMPARISONS[match.group(1)]
    limit = (int(match.group(3)), int(match.group(4)))
    return all(compare(version, limit) for version in versions_of_python)


def _normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()
