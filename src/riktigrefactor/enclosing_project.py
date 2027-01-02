"""Whether a workspace is only a part of a project, so that a refactoring would miss uses of it in the rest.

That is a mistake in the request (see the specification's library-cli-mcp-and-editor-interfaces.md, "Mistakes in a
request"). Nothing above the git repository of the workspace is looked at.
"""

from __future__ import annotations

import os
import re
import warnings
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from riktigrefactor import syntax_trees
from riktigrefactor.protocol import RequestMistakeError
from riktigrefactor.source_files import (
    PYTHON_SUFFIXES,
    Parts,
    imports_of,
    is_directory_of_the_program,
    parts_of,
    python_files,
)
from riktigrefactor.target_python import Target

_PROJECT_FILES = ("pyproject.toml", "setup.py", "setup.cfg")
_WORD = re.compile(r"\w+")


@dataclass(frozen=True)
class _LargerProject:
    directory: Path
    why: str


@dataclass(frozen=True)
class _Surroundings:
    """Where code that uses the workspace is looked for."""

    directory: Path
    levels_below: int | None
    """How many levels of directories below it are looked at; None for all."""


def check_is_a_whole_project(root: Path, target: Target) -> None:
    """Raises `RequestMistakeError`, which names the directory to open instead."""
    larger = _larger_project(root, target)
    if larger is None:
        return
    why = larger.why
    directory = larger.directory
    while larger is not None:
        directory = larger.directory
        larger = _larger_project(directory, target)
    raise RequestMistakeError(
        f"The workspace {root} is only a part of a project: {why}. Use {directory} as the workspace."
    )


def directories_up_to_the_repository(root: Path) -> list[Path]:
    """The directories above the root, nearest first, up to its git repository; none without one."""
    repository = next(filter(_is_repository, [root, *root.parents]), None)
    if repository is None or repository == root:
        return []
    return _directories_between(root, repository)


def _larger_project(root: Path, target: Target) -> _LargerProject | None:
    if _is_repository(root):
        return None
    repository = next(filter(_is_repository, root.parents), None)
    above = _directories_between(root, repository)
    project = next(filter(_has_a_project_file, above), None)
    is_package = _is_package(root) and not _has_a_project_file(root)
    is_part_of_more = project is not None or _is_package(root.parent)
    if is_package and (
        is_part_of_more
        or (repository is not None and not _is_an_import_root(root, target))
    ):
        directory = _directory_of_the_package(root)
        return _LargerProject(directory, f"it is a package, {root.name}")
    if (
        project is not None
        and not _has_a_project_file(root)
        and root.relative_to(project).parts[0] == "src"
    ):
        return _LargerProject(project, f"it is source code of the project in {project}")
    around = repository or project
    if around is not None:
        return _project_that_uses(root, _Surroundings(around, None), target)
    if is_package:
        # Nothing shows where the project ends, so only the nearest files are looked at.
        directory = _directory_of_the_package(root)
        return _project_that_uses(root, _Surroundings(directory, 1), target)
    return None


def _directories_between(root: Path, repository: Path | None) -> list[Path]:
    """The directories above the root, up to the repository, which is one of them."""
    parents = list(root.parents)
    return parents if repository is None else parents[: parents.index(repository) + 1]


def _is_repository(directory: Path) -> bool:
    # Unlike Path.exists before Python 3.14, this is False below a directory that may not be read.
    return os.path.exists(str(directory / ".git"))  # noqa: PTH110


def _has_a_project_file(directory: Path) -> bool:
    return any((directory / name).is_file() for name in _PROJECT_FILES)


def _is_package(directory: Path) -> bool:
    return (directory / "__init__.py").is_file()


def _is_an_import_root(root: Path, target: Target) -> bool:
    """Whether a file imports another one by a name that starts at the root, as scripts in one directory do."""
    modules = _Modules(
        path.relative_to(root).as_posix() for path in python_files(root)[0]
    )
    return any(
        used.import_root == () and not used.is_relative
        for path in sorted(modules.paths)
        for used in _uses(root / path, path, modules, target)
    )


def _directory_of_the_package(package: Path) -> Path:
    """The directory that holds the outermost package around this one, or the one that holds that directory `src`."""
    directory = package.parent
    while _is_package(directory) and not _is_repository(directory):
        directory = directory.parent
    if directory.name == "src" and not _is_repository(directory):
        return directory.parent
    return directory


def _project_that_uses(
    root: Path, surroundings: _Surroundings, target: Target
) -> _LargerProject | None:
    around = surroundings.directory
    prefix = root.relative_to(around).parts
    own = _Modules(
        path.relative_to(around).as_posix() for path in python_files(root)[0]
    )
    others = _Modules(_python_files_outside(root, surroundings))
    for path in sorted(others.paths | own.paths):
        file = around / path
        is_outside = path in others.paths
        directory = Path(path).parent.parts
        for used in _uses(file, path, own, target):
            if not is_outside and len(used.import_root) >= len(prefix):
                continue  # The import works from the workspace too.
            if others.has_a_nearer_module(used, directory):
                continue
            needed = (file, around.joinpath(*used.import_root, "any file"))
            return _LargerProject(
                next(
                    parent
                    for parent in root.parents
                    if all(parent in place.parents for place in needed)
                ),
                f"{file} imports {used.name} from it",
            )
    return None


def _python_files_outside(root: Path, surroundings: _Surroundings) -> Iterator[str]:
    """The paths, relative to the surroundings, of the files of the program outside the root."""
    around = surroundings.directory
    # Unlike Path.iterdir, os.walk skips the directories that may not be read.
    for name, directories, files in os.walk(str(around)):
        here = Path(name)
        level = len(here.relative_to(around).parts)
        directories[:] = [
            directory
            for directory in directories
            if level != surroundings.levels_below
            and here / directory != root
            and is_directory_of_the_program(here / directory)
            and not _is_repository(here / directory)
        ]
        for file in files:
            if file.lower().endswith(PYTHON_SUFFIXES) and not file.startswith("."):
                yield (here / file).relative_to(around).as_posix()


@dataclass(frozen=True)
class _Use:
    name: str
    import_root: Parts
    """The directory where Python has to look for the name to find the module, or that of a file with a relative import."""
    is_relative: bool


class _Modules:
    def __init__(self, paths: Iterable[str]) -> None:
        self.paths = set(paths)
        self.places = {parts_of(path) for path in self.paths}
        self.last_words = {place[-1] for place in self.places if place}
        self._import_roots: dict[str, set[Parts]] = {}
        for place in self.places:
            for start in range(len(place) - 1, -1, -1):
                if not place[start].isidentifier():
                    break
                self._import_roots.setdefault(".".join(place[start:]), set()).add(
                    place[:start]
                )

    def import_root(self, name: str, importer: Parts) -> Parts | None:
        """Where the name is found from a file in the directory: the nearest place around it, or else anywhere."""
        roots = self._import_roots.get(name)
        if not roots:
            return None
        return max(
            sorted(roots), key=lambda root: (_is_around(root, importer), len(root))
        )

    def has_a_nearer_module(self, use: _Use, importer: Parts) -> bool:
        other = self.import_root(use.name, importer)
        if other is None or not _is_around(other, importer):
            return False
        return not _is_around(use.import_root, importer) or len(other) > len(
            use.import_root
        )


def _is_around(import_root: Parts, directory: Parts) -> bool:
    """Whether code in the directory probably finds modules there. A directory `src` serves the project around it."""
    if import_root[-1:] == ("src",):
        import_root = import_root[:-1]
    return directory[: len(import_root)] == import_root


def _uses(file: Path, path: str, modules: _Modules, target: Target) -> Iterator[_Use]:
    """What the file imports of the modules. A file that Python cannot read or parse imports nothing."""
    try:
        text = file.read_bytes().decode("utf-8-sig")
        if modules.last_words.isdisjoint(_WORD.findall(text)):
            return
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            imports = imports_of(path, syntax_trees.parse(text))
    except (OSError, SyntaxError, ValueError, RecursionError):
        return
    directory = Path(path).parent.parts
    for place in sorted(imports.relative & modules.places):
        yield _Use(".".join(place), directory, is_relative=True)
    for name in sorted(imports.absolute):
        import_root = modules.import_root(name, directory)
        if import_root is not None and not target.is_of_the_standard_library(name):
            yield _Use(name, import_root, is_relative=False)
