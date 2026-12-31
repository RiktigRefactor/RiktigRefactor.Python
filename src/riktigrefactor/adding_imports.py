"""What adding an import statement to a file needs: whether the name that it binds is new there, and where it goes."""

from __future__ import annotations

import ast
import re

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_set_from_outside import (
    star_import_that_may_bind,
    why_new_global_is_used_elsewhere,
)
from riktigrefactor.protocol import Location, TextEdit
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.source_statements import (
    is_trivia,
    newline_of,
    start_including_comments_above,
    statement_start,
)
from riktigrefactor.star_imports import globals_given_by_star_imports
from riktigrefactor.workspace import SourceFile


def why_name_is_not_new(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> tuple[str, Location | None] | None:
    """Whether the name is a submodule of the file's package is for the caller to check."""
    if name.startswith("__"):
        return "it starts with two underscores", None
    if context.workspace.target.builtins_has(name):
        return "it is a builtin", None
    if uses_name(context, file, name):
        return f"{file.path} uses it already", None
    star_import = star_import_that_may_bind(context, file, name)
    if star_import is not None:
        return "a star import may bind it", star_import
    used = why_new_global_is_used_elsewhere(context, file, name)
    if used is not None:
        return used
    symbol = Symbol(SymbolKind.BINDING, file.module_key, (), name)
    for other in globals_given_by_star_imports(context.bindings, symbol):
        importer = context.bindings.modules[other.module].file
        if uses_name(context, importer, name):
            why = f"{importer.path} uses it, and has a star import of the module"
            return why, None
    return None


def uses_name(context: AnalyzedWorkspace, file: SourceFile, name: str) -> bool:
    return any(
        name in (occurrence.symbol.name, occurrence.source_name)
        and occurrence.symbol.kind
        not in (SymbolKind.ATTRIBUTE, SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE)
        for occurrence in context.bindings.occurrences_in_file(file.path)
    )


# ---- the module ------------------------------------------------------------------------------------------------------


def is_loaded_above(
    context: AnalyzedWorkspace, file: SourceFile, module: str, index: int
) -> bool:
    """An import among the statements of the file before the one at the index has loaded the module already."""
    return not imports_may_be_lazy(context, file) and any(
        (isinstance(statement, ast.ImportFrom) and statement.module == module)
        or (
            isinstance(statement, ast.Import)
            and any(alias.name == module for alias in statement.names)
        )
        for statement in file.tree.body[:index]
        if not getattr(statement, "is_lazy", False)
        and not getattr(statement, "level", 0)
    )


def imports_may_be_lazy(context: AnalyzedWorkspace, file: SourceFile) -> bool:
    """The file has `__lazy_modules__`, or code of the workspace may call `sys.set_lazy_imports`."""
    if uses_name(context, file, "__lazy_modules__"):
        return True
    if "may make imports lazy" not in context.cache:
        context.cache["may make imports lazy"] = _may_make_imports_lazy(context)
    return bool(context.cache["may make imports lazy"])


def _may_make_imports_lazy(context: AnalyzedWorkspace) -> bool:
    for other in context.workspace.files.values():
        for node in ast.walk(other.tree):
            spelling = getattr(node, "attr", getattr(node, "name", None))
            if isinstance(node, ast.Constant) and isinstance(
                context.parents.of(other, node), ast.Call
            ):
                spelling = node.value
            if spelling == "set_lazy_imports":
                return True
    return False


# ---- the place -------------------------------------------------------------------------------------------------------


def length_of_header(body: list[ast.stmt]) -> int:
    """How many statements the docstring and the imports at the top are."""
    first_after_docstring = int(
        isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
    )
    length = first_after_docstring
    while length < len(body) and isinstance(body[length], (ast.Import, ast.ImportFrom)):
        length += 1
    return length


def edit_adding_lines(
    context: AnalyzedWorkspace, file: SourceFile, index: int, lines: list[str]
) -> TextEdit | None:
    """Adds statements to the module before the one at the index, with blank lines around them where they are usual.

    None where the statement before that one shares its line with other code.
    """
    body = file.tree.body
    if index == 0:
        start = file.position_of_offset(
            start_including_comments_above(file, body[0])
        ).line
        if start == 1:  # comments at the start may be about the whole file
            start = file.position_of_offset(statement_start(file, body[0])).line
        lines = [*lines, *[""] * _blank_lines_before(body[0])]
        return _edit(context, file, file.line_start_offset(start), lines)
    before = body[index - 1]
    if not ends_its_line(file, before):
        return None
    if not (_is_text_of_import(lines[0]) and _is_plain_import(before)):
        lines = ["", *lines]
    after = file.position_of_offset(file.end_offset(before)).line + 1
    if index < len(body) and after <= file.line_count:
        next_line = file.text[
            file.line_start_offset(after) : file.line_text_end_offset(after)
        ]
        if next_line.strip():
            lines = [*lines, *[""] * _blank_lines_before(body[index])]
    return edit_after(context, file, before, lines)


def edit_after(
    context: AnalyzedWorkspace, file: SourceFile, statement: ast.stmt, lines: list[str]
) -> TextEdit:
    line = file.position_of_offset(file.end_offset(statement)).line
    if line < file.line_count:
        return _edit(context, file, file.line_start_offset(line + 1), lines)
    end = len(file.text)
    newline = newline_of(file.text)
    return context.workspace.edit(
        file.path, end, end, "".join(newline + text for text in lines)
    )


def _edit(
    context: AnalyzedWorkspace, file: SourceFile, offset: int, lines: list[str]
) -> TextEdit:
    newline = newline_of(file.text)
    text = "".join(line + newline for line in lines)
    return context.workspace.edit(file.path, offset, offset, text)


def ends_its_line(file: SourceFile, statement: ast.stmt) -> bool:
    end = file.end_offset(statement)
    line = file.position_of_offset(end).line
    rest = file.text[end : file.line_text_end_offset(line)]
    return is_trivia(re.sub(r"^[ \t\f]*;", "", rest))


def _is_text_of_import(line: str) -> bool:
    return line.startswith(("import ", "from "))


def _is_plain_import(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.Import) or (
        isinstance(statement, ast.ImportFrom) and statement.module != "__future__"
    )


def _blank_lines_before(statement: ast.stmt) -> int:
    is_definition = isinstance(
        statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    )
    return 2 if is_definition else 1
