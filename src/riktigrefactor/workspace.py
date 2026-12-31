"""Loading a Python workspace: files, module names, and position/offset conversion.

Offsets are indexes into `SourceFile.text` (Unicode scalar values).
`ast` columns are UTF-8 byte offsets; `SourceFile.offset_of_ast_position` converts them.
"""

from __future__ import annotations

import ast
import bisect
import contextlib
import io
import os
import re
import tokenize
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from riktigrefactor import syntax_trees
from riktigrefactor.enclosing_project import check_is_a_whole_project
from riktigrefactor.names_in_build_files import BuildFile, build_files_in
from riktigrefactor.names_in_stubs import StubFile, stub_files_in
from riktigrefactor.probe_client import ASKS_IN_BATCHES, PROBE
from riktigrefactor.protocol import (
    Location,
    Position,
    RefusalCodes,
    RefusalError,
    RequestMistakeError,
    TextEdit,
    nested_too_deeply,
)
from riktigrefactor.source_files import (
    NamesOfTests,
    connected_files,
    directories_given_to_pytest,
    directory_links,
    doctests_of_text_files,
    evidence_about_src,
    files_that_change_the_import_path,
    files_without_suffix,
    names_of_tests,
    names_the_path_may_be_imported_as,
    paths_through_links,
    python_files,
    text_if_python_script,
    without_suffix,
)
from riktigrefactor.standard_modules import MODULES_FOUND_BEFORE_ANY_FILE
from riktigrefactor.target_python import RUNNING_PYTHON, DoesNotCompileError, Target

_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_UTF8_BYTE_ORDER_MARK = "﻿"


class CannotWriteError(OSError):
    """A file that `Workspace.write_texts` must not write; nothing has been written."""


@dataclass(frozen=True)
class EditSpan:
    start_offset: int
    end_offset: int
    new_text: str


class SourceFile:
    def __init__(
        self,
        path: str,
        text: str,
        has_byte_order_mark: bool = False,
    ) -> None:
        self.path = path
        self.text = text
        self.module_name: str | None = None
        self.is_package_initializer = False
        self.has_byte_order_mark = has_byte_order_mark
        self.paths_through_links: tuple[str, ...] = ()
        """The other paths of the file, through links to directories (see source_files.directory_links)."""
        self._line_starts = [0] + [match.end() for match in _LINE_BREAK.finditer(text)]
        self._line_bytes_cache: dict[int, bytes] = {}
        self.tree = self._parse()

    @property
    def module_key(self) -> str:
        """Identity of the module: its dotted name, or a path-based key when the file is not importable."""
        if self.module_name is not None:
            return self.module_name
        return f"<file:{self.path}>"

    @property
    def containing_package_name(self) -> str:
        """The package that relative imports in this file are relative to ("" for a top-level module)."""
        if self.module_name is None:
            return ""
        if self.is_package_initializer:
            return self.module_name
        return self.module_name.rpartition(".")[0]

    def _parse(self) -> ast.Module:
        try:
            return syntax_trees.parse(self.text, filename=self.path)
        except (SyntaxError, ValueError) as error:
            raise self._not_parseable("does not parse", error) from error
        except RecursionError as error:
            raise nested_too_deeply(self.path) from error

    def check_compiles(self, target: Target) -> None:
        """The parser takes some programs that only the compiler refuses, such as a type parameter without a default
        after one with a default.
        """
        try:
            target.check_compiles(self.path, self.text)
        except DoesNotCompileError as error:
            raise self._not_parseable("does not compile", error) from error
        except RecursionError as error:
            raise nested_too_deeply(self.path) from error

    def _not_parseable(self, what: str, error: Exception) -> RefusalError:
        line = getattr(error, "lineno", None) or 1
        column = getattr(error, "offset", None) or 1
        position = Position(line, column)
        return RefusalError(
            RefusalCodes.FILE_NOT_PARSEABLE,
            f"{self.path} {what}: {error}",
            Location(self.path, position, position),
        )

    @property
    def line_count(self) -> int:
        return len(self._line_starts)

    def line_start_offset(self, line: int) -> int:
        return self._line_starts[line - 1]

    def line_text_end_offset(self, line: int) -> int:
        """Offset just before the line break that ends the line (or the end of the text)."""
        if line < len(self._line_starts):
            next_start = self._line_starts[line]
            end = next_start
            if self.text[end - 1] == "\n":
                end -= 1
                if end > self._line_starts[line - 1] and self.text[end - 1] == "\r":
                    end -= 1
            elif self.text[end - 1] == "\r":
                end -= 1
            return end
        return len(self.text)

    def position_of_offset(self, offset: int) -> Position:
        if not 0 <= offset <= len(self.text):
            raise ValueError(f"offset {offset} is outside {self.path}")
        line_index = bisect.bisect_right(self._line_starts, offset) - 1
        return Position(line_index + 1, offset - self._line_starts[line_index] + 1)

    def offset_of_position(self, position: Position) -> int:
        if not 1 <= position.line <= len(self._line_starts) or position.column < 1:
            raise self._position_outside_the_file(position)
        offset = self._line_starts[position.line - 1] + position.column - 1
        if offset > self.line_text_end_offset(position.line):
            raise self._position_outside_the_file(position)
        return offset

    def _position_outside_the_file(self, position: Position) -> RequestMistakeError:
        line_count = len(self._line_starts)
        if 1 <= position.line <= line_count:
            length = self.line_text_end_offset(position.line) - self.line_start_offset(
                position.line
            )
            why = f"line {position.line} has {length} characters"
        else:
            why = f"it has {line_count} lines"
        if re.search(r"\r(?!\n)", self.text):
            why += ", and a carriage return alone ends a line, as it does for Python"
        return RequestMistakeError(
            f"{position.line}:{position.column} is not a position in {self.path}: {why}."
        )

    def offset_of_ast_position(self, line: int, utf8_column: int) -> int:
        line_start = self._line_starts[line - 1]
        if utf8_column == 0:
            return line_start
        line_end = (
            self._line_starts[line] if line < len(self._line_starts) else len(self.text)
        )
        line_text = self.text[line_start:line_end]
        if line_text.isascii():
            return line_start + utf8_column
        line_bytes = self._line_bytes_cache.get(line)
        if line_bytes is None:
            line_bytes = line_text.encode("utf-8")
            self._line_bytes_cache[line] = line_bytes
        return line_start + len(line_bytes[:utf8_column].decode("utf-8"))

    def start_offset(self, node: Any) -> int:
        return self.offset_of_ast_position(node.lineno, node.col_offset)

    def end_offset(self, node: Any) -> int:
        return self.offset_of_ast_position(node.end_lineno, node.end_col_offset)

    def text_of(self, node: Any) -> str:
        """For messages: the source text on one line, shortened when it is long."""
        text = self.text[self.start_offset(node) : self.end_offset(node)]
        text = " ".join(text.split())
        return text if len(text) <= 60 else f"{text[:57]}..."

    def location_of_offsets(self, start_offset: int, end_offset: int) -> Location:
        return Location(
            self.path,
            self.position_of_offset(start_offset),
            self.position_of_offset(end_offset),
        )

    def location_of_node(self, node: Any) -> Location:
        return self.location_of_offsets(self.start_offset(node), self.end_offset(node))


def module_name_for_path(
    path: str, src_is_package: bool = False
) -> tuple[str | None, bool]:
    """Returns (dotted module name or None when the path is not importable, whether it is a package `__init__.py`).

    A top-level directory `src` is an import root, unless it is itself a package.
    A file with the name of a module that Python finds before any file, such as `time.py`, has no module name.
    """
    parts = without_suffix(path).split("/")
    if len(parts) > 1 and parts[0] == "src" and not src_is_package:
        parts = parts[1:]
    stem = parts[-1]
    is_package_initializer = stem == "__init__"
    module_parts = parts[:-1] if is_package_initializer else parts[:-1] + [stem]
    if (
        not module_parts
        or not all(part.isidentifier() for part in module_parts)
        or module_parts[0] in MODULES_FOUND_BEFORE_ANY_FILE
    ):
        return None, is_package_initializer
    return ".".join(module_parts), is_package_initializer


def _is_not_utf_8(path: str) -> RefusalError:
    return RefusalError(
        RefusalCodes.UNSUPPORTED_ENCODING, f"{path} is not valid UTF-8 source."
    )


def _check_declared_encoding(path: str, data: bytes) -> None:
    """A comment on one of the first two lines can declare an encoding, also one that an edit moved there."""
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    except SyntaxError as error:
        raise _is_not_utf_8(path) from error
    if encoding not in ("utf-8", "utf-8-sig"):
        raise RefusalError(
            RefusalCodes.UNSUPPORTED_ENCODING,
            f"{path} declares the encoding {encoding}, or would after the edits.",
        )


def _decode_source(path: str, data: bytes) -> tuple[str, bool]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise _is_not_utf_8(path) from error
    _check_declared_encoding(path, data)
    has_byte_order_mark = text.startswith(_UTF8_BYTE_ORDER_MARK)
    if has_byte_order_mark:
        text = text[1:]
    return text, has_byte_order_mark


def _questions_about_files(
    root: Path, paths: Iterable[Path]
) -> Iterator[tuple[str, str, tuple[str, ...]]]:
    for path in paths:
        relative = path.relative_to(root).as_posix()
        try:
            text, _ = _decode_source(relative, path.read_bytes())
        except RefusalError:
            continue
        compiler = "compiler_of_the_running_python"
        yield compiler, "tree_digest", (relative, text, "exec")
        yield compiler, "check_compiles", (relative, text)
        yield compiler, "module_scope", (relative, text)


class Workspace:
    """A project root directory and the parsed Python files under it (see source_files.py)."""

    def __init__(
        self,
        root: Path,
        files: Iterable[SourceFile],
        src_is_package: bool = False,
        scripts: Mapping[str, str] | None = None,
        target: Target = RUNNING_PYTHON,
    ) -> None:
        self.root = root
        self.target = target
        self.scripts = dict(scripts or {})
        """The texts of Python scripts without a suffix, and the code of the doctests of text files, which are read but
        never changed."""
        self.src_is_package = src_is_package
        self.files: dict[str, SourceFile] = {
            file.path: file for file in sorted(files, key=lambda f: f.path)
        }
        self.modules: dict[str, SourceFile] = {}
        for file in self.files.values():
            if file.module_name is None:
                continue
            existing = self.modules.get(file.module_name)
            if existing is not None:
                raise RefusalError(
                    RefusalCodes.AMBIGUOUS_MODULE_NAME,
                    f"{existing.path} and {file.path} are both the module {file.module_name}.",
                )
            self.modules[file.module_name] = file
        self.analysis_cache: dict[object, Any] = {}
        self.directory_links: list[tuple[str, str]] = []
        self.files_changing_the_import_path: list[str] = []
        """Files other than Python code that may put directories on `sys.path` (see source_files.py)."""
        self.directories_given_to_pytest: list[tuple[str, tuple[str, ...]]] = []
        """Each configuration file with `pythonpath`, and a directory that it names, relative to the root."""
        self.names_of_tests: list[NamesOfTests] = [NamesOfTests()]
        """How pytest may find tests by their names, by default and with each configuration file."""
        self.build_files: list[BuildFile] = []
        """The build and task files, which can name a module and an object in it (see names_in_build_files.py)."""
        self.stub_files: list[StubFile] = []
        self.contents_read: dict[str, bytes] = {}
        """What each loaded file held when it was read, shared by the workspaces made from this one, so that
        `write_texts` can tell whether the file has changed since."""

    @property
    def root_text(self) -> str:
        return str(self.root)

    @staticmethod
    def load(root: str | Path) -> Workspace:
        root_path = Path(root).resolve()
        if not root_path.is_dir():
            raise RequestMistakeError(f"The workspace directory {root} does not exist.")
        check_is_a_whole_project(root_path)

        contents_read: dict[str, bytes] = {}

        def read(path: Path) -> SourceFile:
            relative = path.relative_to(root_path).as_posix()
            contents_read[relative] = path.read_bytes()
            file = SourceFile(
                relative, *_decode_source(relative, contents_read[relative])
            )
            file.check_compiles(RUNNING_PYTHON)
            return file

        source, held_back = python_files(root_path)
        if PROBE is not None and ASKS_IN_BATCHES:
            PROBE.ask_soon(_questions_about_files(root_path, source))
        files = [read(path) for path in source]
        candidates: dict[str, SourceFile] = {}
        holders: dict[str, str] = {}
        for path, holder in held_back.items():
            try:
                candidate = read(path)
            except RefusalError as refusal:
                if refusal.code in (
                    RefusalCodes.NESTED_TOO_DEEPLY,
                    RefusalCodes.PYTHON_NOT_AVAILABLE,
                ):
                    raise  # the program can import it
                continue  # it is not for this version of Python, so the program cannot import it
            candidates[candidate.path] = candidate
            holders[candidate.path] = holder.relative_to(root_path).as_posix()
        if candidates:
            connected = connected_files(
                {file.path: file.tree for file in files},
                {
                    path: (holders[path], candidate.tree)
                    for path, candidate in candidates.items()
                },
            )
            files += [candidates[path] for path in sorted(connected)]
        texts = {}
        for path in files_without_suffix(root_path):
            text = text_if_python_script(
                path,
                {
                    name
                    for file in files
                    for name in names_the_path_may_be_imported_as(file.path)
                },
            )
            if text is not None:
                texts[path.relative_to(root_path).as_posix()] = text
        for path, code in doctests_of_text_files(root_path).items():
            texts.setdefault(path, code)
        workspace = Workspace._with_module_names(root_path, files)
        workspace.scripts = texts
        workspace.contents_read = contents_read
        workspace.directory_links = directory_links(root_path)
        workspace.files_changing_the_import_path = files_that_change_the_import_path(
            root_path
        )
        workspace.directories_given_to_pytest = directories_given_to_pytest(root_path)
        workspace.names_of_tests = names_of_tests(root_path)
        workspace.build_files = build_files_in(root_path)
        workspace.stub_files = stub_files_in(root_path)
        for file in files:
            file.paths_through_links = paths_through_links(
                file.path, workspace.directory_links
            )
        return workspace

    @staticmethod
    def _with_module_names(root: Path, files: list[SourceFile]) -> Workspace:
        src_is_package = False
        if any(file.path.startswith("src/") for file in files):
            evidence = evidence_about_src({file.path: file.tree for file in files})
            if evidence.of_package is not None and evidence.of_import_root is not None:
                raise RefusalError(
                    RefusalCodes.AMBIGUOUS_MODULE_NAME,
                    f"The directory src is both a package, as {evidence.of_package} uses it, and an import root, as "
                    f"{evidence.of_import_root} uses it, so its modules have two names.",
                )
            has_initializer = any(
                without_suffix(file.path) == "src/__init__" for file in files
            )
            src_is_package = evidence.of_package is not None or (
                has_initializer and evidence.of_import_root is None
            )
        for file in files:
            file.module_name, file.is_package_initializer = module_name_for_path(
                file.path, src_is_package
            )
        return Workspace(root, files, src_is_package)

    @staticmethod
    def from_texts(root: str | Path, texts: Mapping[str, str]) -> Workspace:
        return Workspace._with_module_names(
            Path(root), [SourceFile(path, text) for path, text in texts.items()]
        )

    def with_texts(self, texts: Mapping[str, str]) -> Workspace:
        """A workspace where the given files (relative paths) have new text; other files are shared, not re-parsed."""
        files = dict(self.files)
        for path, text in texts.items():
            _check_declared_encoding(path, text.encode("utf-8", "surrogatepass"))
            old = self.files.get(path)
            files[path] = SourceFile(
                path, text, old.has_byte_order_mark if old else False
            )
            files[path].module_name, files[path].is_package_initializer = (
                module_name_for_path(path, self.src_is_package)
            )
            files[path].paths_through_links = paths_through_links(
                path, self.directory_links
            )
        return self.with_files(files.values())

    def with_files(self, files: Iterable[SourceFile]) -> Workspace:
        """A workspace of these files, with the same other files, such as build files."""
        workspace = Workspace(
            self.root, files, self.src_is_package, self.scripts, self.target
        )
        workspace.directory_links = self.directory_links
        workspace.files_changing_the_import_path = self.files_changing_the_import_path
        workspace.directories_given_to_pytest = self.directories_given_to_pytest
        workspace.names_of_tests = self.names_of_tests
        workspace.build_files = self.build_files
        workspace.stub_files = self.stub_files
        workspace.contents_read = self.contents_read
        return workspace

    def file(self, path: str) -> SourceFile:
        normalized = self.relative_path(path)
        source_file = self.files.get(normalized)
        if source_file is None:
            raise RequestMistakeError(f"{path} is not a Python file of the workspace.")
        return source_file

    def relative_path(self, path: str | Path) -> str:
        """Normalizes a path given relative to the workspace root, or absolute, to the form used as a key."""
        candidate = Path(path)
        if candidate.is_absolute():
            try:
                candidate = candidate.resolve().relative_to(self.root)
            except ValueError:
                return str(path).replace("\\", "/")
        return candidate.as_posix()

    def edit(
        self, file: str, start_offset: int, end_offset: int, new_text: str
    ) -> TextEdit:
        source_file = self.file(file)
        return TextEdit(
            source_file.path,
            source_file.position_of_offset(start_offset),
            source_file.position_of_offset(end_offset),
            new_text,
        )

    def apply_edits(self, edits: Sequence[TextEdit]) -> dict[str, str]:
        """Returns the new text of every file that the edits change or create; edits must not overlap."""
        spans_by_file = self.edit_spans(edits)
        return {
            path: apply_spans(self._text_or_empty(path), spans)
            for path, spans in spans_by_file.items()
        }

    def _text_or_empty(self, path: str) -> str:
        if path in self.files:
            return self.files[path].text
        return ""

    def edit_spans(self, edits: Sequence[TextEdit]) -> dict[str, list[EditSpan]]:
        """The spans of each file; an edit at 1:1 of a file that does not exist creates it, as the protocol says."""
        spans_by_file: dict[str, list[EditSpan]] = {}
        for edit in edits:
            path = self.relative_path(edit.file)
            if path not in self.files and edit.start == edit.end == Position(1, 1):
                if path in spans_by_file:
                    raise RefusalError(
                        RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                        f"Two edits create {path}.",
                    )
                spans_by_file[path] = [EditSpan(0, 0, edit.new_text)]
                continue
            source_file = self.file(edit.file)
            spans_by_file.setdefault(source_file.path, []).append(
                EditSpan(
                    source_file.offset_of_position(edit.start),
                    source_file.offset_of_position(edit.end),
                    edit.new_text,
                )
            )
        return {
            path: sorted(spans, key=lambda s: (s.start_offset, s.end_offset))
            for path, spans in spans_by_file.items()
        }

    def write_texts(self, texts: Mapping[str, str]) -> None:
        """Writes all the files or none: it encodes every text and checks every file before it writes any, and if a write
        fails, it puts back what it wrote and removes what it created.

        Raises `CannotWriteError` for a file that is outside the workspace once links are followed, or that has changed
        since it was read, and for a file to create that is there already.
        """
        contents = {
            self.root / path: self._encoded(path, text) for path, text in texts.items()
        }
        originals = {self.root / path: self._content_to_replace(path) for path in texts}
        for target, original in originals.items():
            if original is not None:
                with target.open("r+b"):
                    pass
        written: list[Path] = []
        created: list[Path] = []
        try:
            for target, content in contents.items():
                missing = [
                    directory
                    for directory in (target.parent, *target.parent.parents)
                    if not directory.exists()
                ]
                target.parent.mkdir(parents=True, exist_ok=True)
                created += reversed(missing)
                written.append(target)
                target.write_bytes(content)
            for path in texts:
                self.contents_read[path] = contents[self.root / path]
        except OSError as error:
            not_restored = self._restore(originals, written, created)
            if not_restored:
                note = f"These files could not be restored: {', '.join(not_restored)}."
                error.__notes__ = [*getattr(error, "__notes__", []), note]
            raise

    def _content_to_replace(self, path: str) -> bytes | None:
        """What the file holds now, or None for a file to create; raises `CannotWriteError` if it must not be written."""
        target = self.root / path
        root = self.root.resolve()
        real_target = target.resolve()
        if root not in real_target.parents:
            raise CannotWriteError(
                f"{path} is a link, or below one, to {real_target}, which is outside the workspace"
            )
        if path not in self.files:
            if os.path.lexists(str(target)):  # Python 3.5 takes no Path
                raise CannotWriteError(f"{path} would be created, but it exists")
            return None
        read = self.contents_read.get(path)
        if not target.exists():
            if read is not None:
                raise CannotWriteError(f"{path} was deleted after it was read")
            return None
        content = target.read_bytes()
        if read is not None and content != read:
            raise CannotWriteError(f"{path} has changed since it was read")
        return content

    def _encoded(self, path: str, text: str) -> bytes:
        prefix = ""
        if path in self.files and self.files[path].has_byte_order_mark:
            prefix = _UTF8_BYTE_ORDER_MARK
        return (prefix + text).encode("utf-8")

    def _restore(
        self,
        originals: Mapping[Path, bytes | None],
        written: list[Path],
        created: list[Path],
    ) -> list[str]:
        not_restored = []
        for target in reversed(written):
            original = originals[target]
            try:
                if original is None:
                    with contextlib.suppress(FileNotFoundError):
                        target.unlink()
                else:
                    target.write_bytes(original)
            except OSError:
                not_restored.append(target.relative_to(self.root).as_posix())
        for directory in reversed(created):
            with contextlib.suppress(OSError):
                directory.rmdir()
        return not_restored


def apply_spans(text: str, spans: Sequence[EditSpan]) -> str:
    ordered = sorted(spans, key=lambda span: (span.start_offset, span.end_offset))
    pieces = []
    cursor = 0
    for span in ordered:
        if span.start_offset < cursor:
            raise RefusalError(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                "The refactoring produced overlapping edits.",
            )
        pieces.append(text[cursor : span.start_offset])
        pieces.append(span.new_text)
        cursor = span.end_offset
    pieces.append(text[cursor:])
    return "".join(pieces)
