"""Which files under a project root are its source, and whether a directory `src` is an import root or a package.

Directories such as `build` and hidden ones mostly hold copies and other people's code, but they can hold a part of the
program. So a file in one is source when the rest of the program imports it, or when it imports the rest of the program.
"""

from __future__ import annotations

import ast
import os
import re
import stat
import sys
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Tuple

from riktigrefactor import syntax_trees
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES

PYTHON_SUFFIXES = (".py", ".pyw")
STUB_SUFFIX = ".pyi"
_TAG_OF_A_JUNCTION = 0xA0000003
_DIRECTORIES_NEVER_READ = {
    "__pycache__",
    "site-packages",
    ".cache",
    ".eggs",
    ".git",
    ".hg",
    ".hypothesis",
    ".ipynb_checkpoints",
    ".mypy_cache",
    ".nox",
    ".pytest_cache",
    ".ruff_cache",
    ".svn",
    ".tox",
}
_DIRECTORIES_READ_WHEN_CONNECTED = {"build", "dist", "node_modules"}
_FUNCTIONS_IMPORTING_BY_NAME = {"import_module", "__import__"}

Parts = Tuple[str, ...]


def without_suffix(path: str) -> str:
    """The path of a Python file without `.py` or `.pyw`."""
    return path.rpartition(".")[0]


def parts_of(path: str) -> Parts:
    """The directories and the name of the module, or the directories of the package that the file initializes."""
    parts = tuple(without_suffix(path).split("/"))
    return parts[:-1] if parts[-1] == "__init__" else parts


def names_the_path_may_be_imported_as(path: str) -> set[str]:
    """Its module name, and each shorter name it has when a directory above it is an import root."""
    parts = parts_of(path)
    names = set()
    for start in range(len(parts) - 1, -1, -1):
        if not parts[start].isidentifier():
            break
        names.add(".".join(parts[start:]))
    return names


def python_files(root: Path) -> tuple[list[Path], dict[Path, Path]]:
    """The files that are source, and those that are source only when connected with them, each with the directory (or
    hidden file) that holds them back.
    """
    source: list[Path] = []
    held_back: dict[Path, Path] = {}

    def visit(directory: Path, holder: Path | None) -> None:
        for entry in directory.iterdir():
            entry_holder = holder
            if holder is None and (
                entry.name.startswith(".")
                or entry.name in _DIRECTORIES_READ_WHEN_CONNECTED
            ):
                entry_holder = entry
            if entry.is_dir():
                is_environment = (entry / "pyvenv.cfg").exists()
                if (
                    entry.name not in _DIRECTORIES_NEVER_READ
                    and not is_environment
                    and not is_link(entry)
                ):
                    visit(entry, entry_holder)
            elif entry.suffix.lower() in PYTHON_SUFFIXES:  # Windows imports `mod.PY`
                if holder is None and not entry.name.startswith("."):
                    source.append(entry)
                else:
                    held_back[entry] = entry_holder or entry

    visit(root, None)
    return sorted(source), held_back


def is_link(path: Path) -> bool:
    """A symbolic link, or a junction of Windows, which Python follows as it follows a symbolic link."""
    return path.is_symlink() or _is_junction(path)


def _is_junction(path: Path) -> bool:
    if sys.version_info < (3, 12):
        if sys.platform != "win32":
            return False
        try:
            return _reparse_tag(path) == _TAG_OF_A_JUNCTION
        except (OSError, ValueError):
            return False
    return path.is_junction()


def _reparse_tag(path: Path) -> int:
    if sys.version_info < (3, 8):
        if not path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return 0
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.FindFirstFileW.restype = wintypes.HANDLE
        kernel.FindClose.argtypes = [wintypes.HANDLE]
        found = wintypes.WIN32_FIND_DATAW()
        handle = kernel.FindFirstFileW(str(path), ctypes.byref(found))
        if handle == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        kernel.FindClose(handle)
        return found.dwReserved0
    return path.lstat().st_reparse_tag


def directory_links(root: Path) -> list[tuple[str, str]]:
    """Each link in the workspace to a directory that holds files of the workspace, as the path that the link gives them
    and the path of that directory, both relative to the root ("" is the root): the files below have both paths, so
    their modules have a name for each.
    """
    links: list[tuple[str, str]] = []
    pending = [root]
    while pending:
        for entry in pending.pop().iterdir():
            if (
                not entry.is_dir()
                or entry.name in _DIRECTORIES_NEVER_READ
                or (entry / "pyvenv.cfg").exists()
            ):
                continue
            if not is_link(entry):
                pending.append(entry)
                continue
            link = entry.relative_to(root).as_posix()
            target = entry.resolve()
            if root in (target, *target.parents):
                relative = target.relative_to(root).as_posix()
                links.append((link, "" if relative == "." else relative))
            elif target in root.parents:
                links.append((f"{link}/{root.relative_to(target).as_posix()}", ""))
    return sorted(links)


def paths_through_links(path: str, links: list[tuple[str, str]]) -> tuple[str, ...]:
    """The other paths of a file below the targets of the links (see directory_links)."""
    paths = []
    for link, target in links:
        if target == "":
            paths.append(f"{link}/{path}")
        elif path.startswith(f"{target}/"):
            paths.append(f"{link}{path[len(target) :]}")
    return tuple(paths)


def files_without_suffix(root: Path) -> list[Path]:
    """Files such as `bin/report`, which can be scripts."""
    return sorted(path for path in _files_of_the_program(root) if not path.suffix)


def _files_of_the_program(root: Path) -> Iterator[Path]:
    """Every file under the root, outside hidden directories and those that are never read or read only when connected."""
    pending = [root]
    while pending:
        for entry in pending.pop().iterdir():
            if entry.is_dir():
                if is_directory_of_the_program(entry):
                    pending.append(entry)
            elif not _is_hidden_or_not_of_the_program(entry.name):
                yield entry


def is_directory_of_the_program(directory: Path) -> bool:
    return not (
        _is_hidden_or_not_of_the_program(directory.name)
        # Unlike Path.exists before Python 3.14, this is False below a directory that may not be read.
        or os.path.exists(str(directory / "pyvenv.cfg"))  # noqa: PTH110
        or is_link(directory)
    )


def _is_hidden_or_not_of_the_program(name: str) -> bool:
    return (
        name.startswith(".")
        or name in _DIRECTORIES_NEVER_READ | _DIRECTORIES_READ_WHEN_CONNECTED
    )


def doctests_of_text_files(root: Path) -> dict[str, str]:
    """The code of the examples in each text file that has a doctest, such as `README.rst` or `tests/usage.txt`, which
    `doctest.testfile`, `python -m doctest`, and `pytest --doctest-glob` run; by the path relative to the root.
    """
    found = {}
    for path in _files_of_the_program(root):
        if not path.suffix or path.suffix.lower() in PYTHON_SUFFIXES:
            continue
        if path.stat().st_size > _LARGEST_SCRIPT:
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        lines = [line.lstrip() for line in text.splitlines()]
        if any(line.startswith(">>>") for line in lines):
            found[path.relative_to(root).as_posix()] = "\n".join(
                line[3:] for line in lines if line.startswith((">>>", "..."))
            )
    return found


_LARGEST_SCRIPT = 1_000_000


def files_that_change_the_import_path(root: Path) -> list[str]:
    """The paths of `.pth` files, which `site` reads, and of files that name PYTHONPATH, such as an environment file: either
    may put other directories on `sys.path`. Developer scripts are not read.
    """
    return sorted(
        entry.relative_to(root).as_posix()
        for entry in files_under(root)
        if entry.suffix == ".pth"
        or (not _is_developer_script(entry) and _names_pythonpath(entry))
    )


_PYTEST_CONFIGURATION_FILES = {
    ".pytest.ini",
    ".pytest.toml",
    "pyproject.toml",
    "pytest.ini",
    "pytest.toml",
    "setup.cfg",
    "tox.ini",
}
_PYTHONPATH_OF_PYTEST = re.compile(
    r"^[ \t]*pythonpath[ \t]*=[ \t]*(\[[^\]]*\]|[^\r\n]*(?:\r?\n[ \t]+[^\r\n]*)*)",
    re.MULTILINE,
)


_NAMES_OF_TESTS = re.compile(
    r"^[ \t]*python_(functions|classes)[ \t]*=[ \t]*(\[[^\]]*\]|[^\r\n]*(?:\r?\n[ \t]+[^\r\n]*)*)",
    re.MULTILINE,
)


def directories_given_to_pytest(root: Path) -> list[tuple[str, Parts]]:
    """Each configuration file that may set `pythonpath` for pytest, and each directory it names, relative to the root.

    The section is not looked at, and a directory outside the root is left out.
    """
    found = []
    for entry in files_under(root):
        if entry.name not in _PYTEST_CONFIGURATION_FILES:
            continue
        text = entry.read_bytes().decode("utf-8", "replace")
        for value in _PYTHONPATH_OF_PYTEST.findall(text):
            for given in re.findall(r"""[^\s"',\[\]]+""", value):
                directory = _parts_below(root, entry.parent, given)
                if directory is not None:
                    found.append((entry.relative_to(root).as_posix(), directory))
    return sorted(set(found))


@dataclass(frozen=True)
class NamesOfTests:
    """How pytest finds tests: a name starts with one of these, or matches one with `*`, `?` or `[`."""

    functions: tuple[str, ...] = ("test",)
    classes: tuple[str, ...] = ("Test",)


def names_of_tests(root: Path) -> list[NamesOfTests]:
    """What each configuration file says with `python_functions` and `python_classes`, and first the default, since the
    tool does not know which file pytest uses. The section is not looked at.
    """
    found = [NamesOfTests()]
    for entry in sorted(files_under(root)):
        if entry.name not in _PYTEST_CONFIGURATION_FILES:
            continue
        text = entry.read_bytes().decode("utf-8", "replace")
        given: dict[str, tuple[str, ...]] = {"functions": (), "classes": ()}
        for key, value in _NAMES_OF_TESTS.findall(text):
            given[key] += tuple(re.findall(r"""[^\s"',\[\]]+|\[[^\s"',\]]+\]""", value))
        if any(given.values()):
            found.append(
                NamesOfTests(
                    given["functions"] or NamesOfTests.functions,
                    given["classes"] or NamesOfTests.classes,
                )
            )
    return found


def _parts_below(root: Path, directory: Path, given: str) -> Parts | None:
    parts = list(directory.relative_to(root).parts)
    if given.startswith("/"):
        return None
    for part in given.replace("\\", "/").split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return tuple(parts)


def build_files(root: Path) -> list[str]:
    """The paths of the files that may name objects (see names_in_build_files.py)."""
    return sorted(
        entry.relative_to(root).as_posix()
        for entry in files_under(root)
        if is_read_for_names(entry.name)
    )


_SUFFIXES_OF_FILES_READ_FOR_NAMES = {
    ".ini",
    ".cfg",
    ".conf",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
}
_NAMES_OF_DEVELOPER_SCRIPTS = {
    "Makefile",
    "makefile",
    "GNUmakefile",
    "Dockerfile",
    "Containerfile",
    "justfile",
    "Justfile",
    ".justfile",
}
_SUFFIXES_OF_DEVELOPER_SCRIPTS = {
    ".mk",
    ".make",
    ".sh",
    ".bash",
    ".zsh",
    ".bat",
    ".cmd",
    ".ps1",
    ".just",
    ".dockerfile",
}


def is_read_for_names(name: str) -> bool:
    """`entry_points.txt`, `pyproject.toml`, and files that may configure logging."""
    if name == "entry_points.txt":
        return True
    return (
        "." in name
        and name[name.rindex(".") :].lower() in _SUFFIXES_OF_FILES_READ_FOR_NAMES
    )


def _is_developer_script(path: Path) -> bool:
    if path.name in _NAMES_OF_DEVELOPER_SCRIPTS or path.name.startswith("Dockerfile."):
        return True
    return path.suffix.lower() in _SUFFIXES_OF_DEVELOPER_SCRIPTS


def files_under(root: Path) -> Iterator[Path]:
    """Every file under the root, outside the directories that are never read."""
    pending = [root]
    while pending:
        for entry in pending.pop().iterdir():
            if entry.is_dir():
                if (
                    not entry.name.startswith(".")
                    and entry.name not in _DIRECTORIES_NEVER_READ
                    and not (entry / "pyvenv.cfg").exists()
                    and not is_link(entry)
                ):
                    pending.append(entry)
            else:
                yield entry


def _names_pythonpath(path: Path) -> bool:
    try:
        return (
            path.stat().st_size <= _LARGEST_SCRIPT
            and b"PYTHONPATH" in path.read_bytes()
        )
    except OSError:
        return False


def is_python_file_that_may_be_source(path: str) -> bool:
    """Whether a Python file at the path, relative to the root, is source, or is source when connected with it."""
    *directories, name = path.split("/")
    return name[
        name.rfind(".") :
    ].lower() in PYTHON_SUFFIXES and _DIRECTORIES_NEVER_READ.isdisjoint(directories)


def is_read_besides_python_files(path: str, content: bytes) -> bool:
    """Whether the tool reads a file with the path, relative to the root, and the content, other than a Python file: a
    build file, a stub, one that may change the import path, a script without a suffix, or a text file with doctests.
    """
    *directories, name = path.split("/")
    if any(
        directory.startswith(".") or directory in _DIRECTORIES_NEVER_READ
        for directory in directories
    ):
        return False
    suffix = Path(name).suffix.lower()
    if suffix in PYTHON_SUFFIXES:
        return False
    if suffix in (".pth", STUB_SUFFIX) or is_read_for_names(name):
        return True
    if b"PYTHONPATH" in content and not _is_developer_script(Path(name)):
        return True
    if not suffix:
        return _is_python_with_an_import(content)
    return any(line.lstrip().startswith(b">>>") for line in content.splitlines())


def _is_python_with_an_import(content: bytes) -> bool:
    if content.startswith(b"#!"):
        return b"python" in content.partition(b"\n")[0]
    if b"import" not in content:
        return False
    try:
        syntax_trees.parse(content.decode("utf-8"))
    except (SyntaxError, ValueError, RecursionError):
        return False
    return True


def text_if_python_script(path: Path, modules: set[str]) -> str | None:
    """The text of a file that starts with a Python shebang, or that is Python and imports one of the modules."""
    if path.stat().st_size > _LARGEST_SCRIPT:
        return None
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    first_line = text.partition("\n")[0]
    if first_line.startswith("#!"):
        return text if "python" in first_line else None
    if "import" not in text:
        return None
    try:
        imports = imports_of(path.name, syntax_trees.parse(text))
    except (SyntaxError, ValueError):
        return None
    except RecursionError:
        return text  # nested too deeply to look, but Python may run it
    return None if modules.isdisjoint(imports.absolute) else text


@dataclass
class ImportsOfFile:
    absolute: set[str] = field(default_factory=set)
    """Dotted names of what may be modules: `from a import b` has `a` and `a.b`."""
    relative: set[Parts] = field(default_factory=set)
    """The same for relative imports, as paths from the project root."""
    bases_of_relative: set[Parts] = field(default_factory=set)
    """The directories that must be packages for the relative imports to work."""
    in_strings: set[str] = field(default_factory=set)
    """Strings that look like dotted names, such as a path for mock.patch."""


def imports_of(path: str, tree: ast.Module) -> ImportsOfFile:
    found = ImportsOfFile()
    directory = tuple(path.split("/"))[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.absolute |= {
                name for alias in node.names for name in _with_parents(alias.name)
            }
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            found.absolute |= {
                *_with_parents(node.module),
                *(f"{node.module}.{alias.name}" for alias in node.names),
            }
        elif isinstance(node, ast.ImportFrom) and node.level <= len(directory) + 1:
            base = directory[: len(directory) - (node.level - 1)]
            found.bases_of_relative.add(base)
            module = (*base, *(node.module.split(".") if node.module else ()))
            found.relative |= {
                *(module[:length] for length in range(len(base), len(module) + 1)),
                *((*module, alias.name) for alias in node.names),
            }
        elif (
            isinstance(node, ast.Call)
            and node.args
            and isinstance(node.args[0], ast.Constant)
        ):
            function = getattr(node.func, "id", getattr(node.func, "attr", None))
            if function in _FUNCTIONS_IMPORTING_BY_NAME and isinstance(
                node.args[0].value, str
            ):
                found.absolute |= _with_parents(node.args[0].value)
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "." in node.value[1:-1]
        ):
            if all(part.isidentifier() for part in node.value.split(".")):
                found.in_strings.add(node.value)
    return found


def _with_parents(name: str) -> set[str]:
    parts = name.split(".")
    return {".".join(parts[:length]) for length in range(1, len(parts) + 1)}


def connected_files(
    source: Mapping[str, ast.Module], held_back: Mapping[str, tuple[str, ast.Module]]
) -> set[str]:
    """The files held back that source imports, or that import source, directly or through one another.

    A file that imports something which its own directory also holds, such as `build/lib/pkg/a.py` importing `pkg`,
    means that one: it is a copy of the program.
    """
    own_places = _places(held_back)
    own_places |= {
        (*place[:-2], "*", place[-1]) for place in own_places if len(place) >= 2
    }
    candidates = {path: imports_of(path, tree) for path, (_, tree) in held_back.items()}
    connected: set[str] = set()
    names = {
        name for path in source for name in names_the_path_may_be_imported_as(path)
    }
    places = {parts_of(path) for path in source}
    pending = [imports_of(path, tree) for path, tree in source.items()]

    def is_in_own_directory(path: str, top: str) -> bool:
        holder = tuple(held_back[path][0].split("/"))
        directory = tuple(path.split("/"))[:-1]
        return any(
            (*directory[:length], top) in own_places
            or (*directory[:length], "*", top) in own_places
            for length in range(len(holder), len(directory) + 1)
        )

    def imports_source(path: str) -> bool:
        imports = candidates[path]
        if any(place in places for place in imports.relative):
            return True
        return any(
            name in names
            and name.partition(".")[0] not in STANDARD_LIBRARY_MODULES
            and not is_in_own_directory(path, name.partition(".")[0])
            for name in imports.absolute
        )

    while True:
        wanted_names = {
            name
            for imports in pending
            for name in imports.absolute | imports.in_strings
            if name not in names
        }
        wanted_names = {
            name
            for name in wanted_names
            if name.partition(".")[0] not in STANDARD_LIBRARY_MODULES
        }
        wanted_places = {place for imports in pending for place in imports.relative}
        added = [
            path
            for path in candidates
            if path not in connected
            and (
                parts_of(path) in wanted_places
                or not wanted_names.isdisjoint(names_the_path_may_be_imported_as(path))
                or imports_source(path)
            )
        ]
        if not added:
            return connected
        connected.update(added)
        for path in added:
            names |= names_the_path_may_be_imported_as(path)
            places.add(parts_of(path))
        pending = [candidates[path] for path in added]


def _places(paths: Iterable[str]) -> set[Parts]:
    """The files and the directories that hold them, without suffixes."""
    return {
        parts[:length]
        for path in paths
        for parts in [tuple(without_suffix(path).split("/"))]
        for length in range(1, len(parts) + 1)
    }


@dataclass(frozen=True)
class EvidenceAboutSrc:
    of_package: str | None
    """A file that imports `src` or from it, or that has a relative import which needs `src` to be a package."""
    of_import_root: str | None
    """A file that imports a module of `src` without naming `src`."""


def evidence_about_src(source: Mapping[str, ast.Module]) -> EvidenceAboutSrc:
    places = _places(source)
    of_package = of_import_root = None
    for path, tree in source.items():
        imports = imports_of(path, tree)
        if ("src",) in imports.bases_of_relative or any(
            _names_a_place_in_src(name, places)
            for name in imports.absolute | imports.in_strings
        ):
            of_package = of_package or path
        directory = tuple(path.split("/"))[:-1]
        for name in imports.absolute:
            top = name.partition(".")[0]
            is_next_to_the_file = directory != ("src",) and (*directory, top) in places
            if (
                ("src", top) in places
                and (top,) not in places
                and not is_next_to_the_file
            ):
                if top not in STANDARD_LIBRARY_MODULES:
                    of_import_root = of_import_root or path
    return EvidenceAboutSrc(of_package, of_import_root)


def _names_a_place_in_src(name: str, places: set[Parts]) -> bool:
    parts = tuple(name.split("."))
    return parts == ("src",) or (parts[0] == "src" and parts[:2] in places)
