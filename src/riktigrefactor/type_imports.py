"""The imports that a new type needs, for the option `typeImports` of Add Type Annotation and Change Type Annotation.

They are written under `if TYPE_CHECKING:`, where they never run. So they bind nothing while the program runs, and what
runs is only that `if`, and `from typing import TYPE_CHECKING` where the file does not have it yet.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator
from typing import Union

from riktigrefactor import syntax_trees
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    code_that_may_see_a_new_global,
)
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.module_import_effects import (
    is_listed_standard_module,
    is_standard_module_without_effects,
    names_of_submodules,
    why_standard_module_may_have_effects,
)
from riktigrefactor.names_set_from_outside import (
    is_bound_above,
    star_import_that_may_bind,
    why_new_global_is_used_elsewhere,
)
from riktigrefactor.protocol import (
    TYPE_IMPORTS_OPTION,
    Location,
    RefusalError,
    TextEdit,
)
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.source_statements import (
    is_trivia,
    newline_of,
    start_including_comments_above,
    statement_start,
)
from riktigrefactor.star_imports import globals_given_by_star_imports
from riktigrefactor.type_checking_constant import (
    is_type_checking,
    where_type_checking_may_be_set,
)
from riktigrefactor.workspace import SourceFile

ImportStatement = Union[ast.Import, ast.ImportFrom]
_IMPORT_OF_TYPE_CHECKING = "from typing import TYPE_CHECKING"
_TYPE_CHECKING = _IMPORT_OF_TYPE_CHECKING.rpartition(" ")[2]
"""Written so because riktig-py takes a string that is only this name for one that may set it, also in its own source."""
_NAMES_FOR_TYPE_CHECKERS = {_TYPE_CHECKING, "MYPY"}
_INDENTATION = "    "


class TypeImportCodes:
    """The refusal codes of `typeImports` (see refusal-codes.md)."""

    TYPE_IMPORT_NOT_SUPPORTED = "type-import-not-supported"
    TYPE_IMPORT_NAME_TAKEN = "type-import-name-taken"
    TYPE_CHECKING_NOT_CERTAIN = "type-checking-not-certain"


class TypeImports:
    """The imports that the file lacks, and where they go."""

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        texts: Iterable[str],
        names_in_types: set[str],
        target: Location,
    ) -> None:
        self.context = context
        self.file = file
        self.names_in_types = names_in_types
        self.target = target
        self.imports = self._missing_imports(texts)
        self.block: ast.If | None = None
        """The one that the file has."""
        self.index = 0
        """Of the statement that a new block goes before."""
        self.test = _TYPE_CHECKING
        self.adds_type_checking = False
        if self.imports:
            self._find_place()

    # ---- the imports -------------------------------------------------------------------------------------------

    def _missing_imports(self, texts: Iterable[str]) -> list[ImportStatement]:
        found: list[ImportStatement] = []
        new_names: dict[str, tuple[object, ...]] = {}
        for text in texts:
            statement = self._parsed_import(text)
            missing = []
            for alias in statement.names:
                name = _bound_name(alias)
                if name not in self.names_in_types:
                    raise self._not_supported(
                        f"{text!r} binds {name}, which no type that is given uses"
                    )
                source = _source_of(statement, alias)
                if new_names.get(name) == source or self._has_import(name, source):
                    continue
                if name in new_names:
                    raise self._name_taken(name, "two of the imports bind it")
                self._check_is_new(name)
                new_names[name] = source
                missing.append(alias)
            if missing:
                statement.names = missing
                found.append(statement)
        return found

    def _parsed_import(self, text: str) -> ImportStatement:
        text = text.strip()
        if re.search(r"[\r\n#]", text):
            raise self._not_supported(f"{text!r} is not on one line without a comment")
        try:
            body = syntax_trees.parse(text).body
        except (SyntaxError, ValueError):
            raise self._not_supported(f"{text!r} is not Python") from None
        [statement] = body if len(body) == 1 else [None]
        if not isinstance(statement, (ast.Import, ast.ImportFrom)):
            raise self._not_supported(f"{text!r} is not one import statement")
        if getattr(statement, "is_lazy", False):
            raise self._not_supported(f"{text!r} is a lazy import")
        if isinstance(statement, ast.ImportFrom) and statement.module == "__future__":
            raise self._not_supported(f"{text!r} changes how the file compiles")
        if any(alias.name == "*" for alias in statement.names):
            raise self._not_supported(f"{text!r} does not say which names it binds")
        return statement

    def _has_import(self, name: str, source: tuple[object, ...]) -> bool:
        """The module gets the name from the same place already, and from nowhere else."""
        bindings = self.context.bindings.binding_occurrences_of(self._global(name))
        if len(bindings) != 1 or not isinstance(bindings[0].node, ast.alias):
            return False
        [binding] = bindings
        statement = self.context.parents.of(self.file, binding.node)
        return (
            binding.file == self.file.path
            and isinstance(statement, (ast.Import, ast.ImportFrom))
            and isinstance(binding.node, ast.alias)
            and _source_of(statement, binding.node) == source
        )

    def _global(self, name: str) -> Symbol:
        return Symbol(SymbolKind.BINDING, self.file.module_key, (), name)

    def _check_is_new(self, name: str) -> None:
        if name.startswith("__"):
            raise self._name_taken(name, "it starts with two underscores")
        if self.context.workspace.target.builtins_has(name):
            raise self._name_taken(name, "it is a builtin")
        if self._uses_name(self.file, name):
            raise self._name_taken(name, f"{self.file.path} uses it already")
        if self._is_name_of_a_submodule(name):
            raise self._name_taken(name, "it is, or may be, the name of a submodule")
        star_import = star_import_that_may_bind(self.context, self.file, name)
        if star_import is not None:
            raise self._name_taken(name, "a star import may bind it", star_import)
        used = why_new_global_is_used_elsewhere(self.context, self.file, name)
        if used is not None:
            raise self._name_taken(name, *used)
        for other in globals_given_by_star_imports(
            self.context.bindings, self._global(name)
        ):
            importer = self.context.bindings.modules[other.module].file
            if self._uses_name(importer, name):
                why = f"{importer.path} uses it, and has a star import of the module"
                raise self._name_taken(name, why)

    def _uses_name(self, file: SourceFile, name: str) -> bool:
        return any(
            name in (occurrence.symbol.name, occurrence.source_name)
            and occurrence.symbol.kind
            not in (SymbolKind.ATTRIBUTE, SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE)
            for occurrence in self.context.bindings.occurrences_in_file(file.path)
        )

    def _is_name_of_a_submodule(self, name: str) -> bool:
        """Code that makes a plain module a package, with `__path__`, does not matter: nothing reads the new name."""
        workspace = self.context.workspace
        return f"{self.file.module_key}.{name}" in workspace.modules or (
            self.file.is_package_initializer
            and name in names_of_submodules(workspace, self.file)
        )

    def _not_supported(self, why: str) -> RefusalError:
        return RefusalError(
            TypeImportCodes.TYPE_IMPORT_NOT_SUPPORTED,
            f"{why}.",
            self.target,
            f"Give in {TYPE_IMPORTS_OPTION} only import statements such as `from shop import Order`, of names that "
            "the types use.",
        )

    def _name_taken(
        self, name: str, why: str, where: Location | None = None
    ) -> RefusalError:
        return RefusalError(
            TypeImportCodes.TYPE_IMPORT_NAME_TAKEN,
            f"The import of {name} needs a name that is new in the file: {why}.",
            where or self.target,
            "Give it another name with `as` in the import, and use that in the type.",
        )

    # ---- where they go -----------------------------------------------------------------------------------------

    def _find_place(self) -> None:
        where = where_type_checking_may_be_set(self.context)
        if where is not None:
            raise self._not_certain("code may set typing.TYPE_CHECKING", where)
        self.block = next(self._usable_blocks(), None)
        if self.block is not None:
            return
        body = self.file.tree.body
        self.index = _length_of_header(body)
        imported = next(self._imports_of_type_checking(), None)
        if imported is None:
            self.adds_type_checking = True
            self._check_type_checking_can_be_added()
        else:
            statement, self.test = imported
            self.index = max(self.index, body.index(statement) + 1)
        self._check_loading_typing_does_nothing()

    def _usable_blocks(self) -> Iterator[ast.If]:
        for statement in self.file.tree.body:
            if (
                isinstance(statement, ast.If)
                and is_type_checking(self.context, self.file, statement.test)
                and self._text_before(statement.body[0]).strip(" \t") == ""
                and self._ends_its_line(statement.body[-1])
            ):
                yield statement

    def _text_before(self, statement: ast.stmt) -> str:
        """On its line."""
        start = statement_start(self.file, statement)
        line = self.file.position_of_offset(start).line
        return self.file.text[self.file.line_start_offset(line) : start]

    def _ends_its_line(self, statement: ast.stmt) -> bool:
        file = self.file
        end = file.end_offset(statement)
        line = file.position_of_offset(end).line
        rest = file.text[end : file.line_text_end_offset(line)]
        return is_trivia(re.sub(r"^[ \t\f]*;", "", rest))

    def _imports_of_type_checking(self) -> Iterator[tuple[ast.stmt, str]]:
        """Statements of the module that import it, or `typing`, with the expression that it is after them."""
        for statement in self.file.tree.body:
            if isinstance(statement, ast.ImportFrom):
                member, attribute = _TYPE_CHECKING, ""
            elif isinstance(statement, ast.Import):
                member, attribute = "", f".{_TYPE_CHECKING}"
            else:
                continue
            for alias in statement.names:
                name = _bound_name(alias)
                symbol = self._global(name)
                bindings = self.context.bindings
                if (
                    alias.name == (member or "typing")
                    and bindings.origin_of(symbol)
                    == Symbol(SymbolKind.EXTERNAL, "typing", (), member)
                    and len(bindings.binding_occurrences_of(symbol)) == 1
                ):
                    yield statement, name + attribute

    def _check_type_checking_can_be_added(self) -> None:
        """The import of it runs, and the module has one more global then."""
        workspace, bindings = self.context.workspace, self.context.bindings
        symbol = self._global(_TYPE_CHECKING)
        if self._uses_name(self.file, _TYPE_CHECKING):
            raise self._not_certain(
                f"{self.file.path} uses the name {_TYPE_CHECKING} for something that is not certainly that of typing"
            )
        if self._is_name_of_a_submodule(_TYPE_CHECKING):
            raise self._not_certain(
                f"{_TYPE_CHECKING} is, or may be, the name of a submodule"
            )
        used = why_new_global_is_used_elsewhere(self.context, self.file, _TYPE_CHECKING)
        if used is not None:
            raise self._may_be_seen(*used)
        for importer in globals_given_by_star_imports(bindings, symbol):
            raise self._may_be_seen(
                f"a star import gives {importer.module} the names of the module"
            )
        if bindings.meanings.may_be_passed_on(self.file.module_key):
            raise self._may_be_seen("the module is used as a value")
        seen = self._read_of_an_unknown_object() or code_that_may_see_a_new_global(
            self.context, symbol
        )
        if seen is not None:
            raise self._may_be_seen(*seen)

    def _check_loading_typing_does_nothing(self) -> None:
        workspace = self.context.workspace
        if not is_standard_module_without_effects(workspace, "typing") and not (
            is_listed_standard_module(workspace, "typing") and self._typing_is_loaded()
        ):
            raise self._not_certain(
                why_standard_module_may_have_effects(workspace, "typing")
            )

    def _typing_is_loaded(self) -> bool:
        """An import above has loaded it already."""
        return not self._imports_may_be_lazy() and any(
            (isinstance(statement, ast.ImportFrom) and statement.module == "typing")
            or (
                isinstance(statement, ast.Import)
                and any(alias.name == "typing" for alias in statement.names)
            )
            for statement in self.file.tree.body[: self.index]
            if not getattr(statement, "is_lazy", False)
            and not getattr(statement, "level", 0)
        )

    def _imports_may_be_lazy(self) -> bool:
        """The file has `__lazy_modules__`, or code of the workspace may call `sys.set_lazy_imports`."""
        if self._uses_name(self.file, "__lazy_modules__"):
            return True
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                spelling = getattr(node, "attr", getattr(node, "name", None))
                if isinstance(node, ast.Constant) and isinstance(
                    self.context.parents.of(file, node), ast.Call
                ):
                    spelling = node.value
                if spelling == "set_lazy_imports":
                    return True
        return False

    def _read_of_an_unknown_object(self) -> tuple[str, Location] | None:
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.Attribute) and node.attr == _TYPE_CHECKING:
                    holder = self.context.bindings.meanings.of_expression(
                        file, node.value
                    ).certain
                    if (
                        holder is None
                        or holder.kind not in (SymbolKind.EXTERNAL, SymbolKind.MODULE)
                        or holder.module == self.file.module_key
                    ):
                        return (
                            f"{file.text_of(node)} may read it",
                            file.location_of_node(node),
                        )
        return None

    def _may_be_seen(self, why: str, where: Location | None = None) -> RefusalError:
        return self._not_certain(
            f"the module would have a new global {_TYPE_CHECKING}, and that may be seen: {why}",
            where,
        )

    def _not_certain(self, why: str, where: Location | None = None) -> RefusalError:
        return RefusalError(
            TypeImportCodes.TYPE_CHECKING_NOT_CERTAIN,
            f"The import for the type cannot go under `if TYPE_CHECKING:` for certain: {why}.",
            where or self.target,
            f"Write `{_IMPORT_OF_TYPE_CHECKING}` and an `if {_TYPE_CHECKING}:` with the import by hand, if that changes "
            "nothing.",
        )

    # ---- the change --------------------------------------------------------------------------------------------

    def edits(self) -> list[TextEdit]:
        if not self.imports:
            return []
        if self.block is not None:
            return [self._edit_in_block(self.block)]
        return [self._edit_with_new_block()]

    def _edit_in_block(self, block: ast.If) -> TextEdit:
        indentation = self._text_before(block.body[0])
        return self._edit_after(block.body[-1], self._lines_of_imports(indentation))

    def _edit_with_new_block(self) -> TextEdit:
        lines = [f"if {self.test}:", *self._lines_of_imports(_INDENTATION)]
        if self.adds_type_checking:
            lines = [_IMPORT_OF_TYPE_CHECKING, "", *lines]
        file, body = self.file, self.file.tree.body
        if self.index == 0:
            start = file.position_of_offset(
                start_including_comments_above(file, body[0])
            ).line
            if start == 1:  # comments at the start may be about the whole file
                start = file.position_of_offset(statement_start(file, body[0])).line
            lines += [""] * _blank_lines_before(body[0])
            offset = file.line_start_offset(start)
            return self._edit(offset, lines)
        before = body[self.index - 1]
        if not self._ends_its_line(before):
            raise self._not_certain(
                "the last import at the top shares its line with other code",
                file.location_of_node(before),
            )
        if not self.adds_type_checking or not _is_plain_import(before):
            lines = ["", *lines]
        after = file.position_of_offset(file.end_offset(before)).line + 1
        if self.index < len(body) and after <= file.line_count:
            next_line = file.text[
                file.line_start_offset(after) : file.line_text_end_offset(after)
            ]
            if next_line.strip():
                lines += [""] * _blank_lines_before(body[self.index])
        return self._edit_after(before, lines)

    def _lines_of_imports(self, indentation: str) -> list[str]:
        return [indentation + _text_of(statement) for statement in self.imports]

    def _edit_after(self, statement: ast.stmt, lines: list[str]) -> TextEdit:
        file = self.file
        line = file.position_of_offset(file.end_offset(statement)).line
        if line < file.line_count:
            return self._edit(file.line_start_offset(line + 1), lines)
        end = len(file.text)
        newline = newline_of(file.text)
        return self.context.workspace.edit(
            file.path, end, end, "".join(newline + text for text in lines)
        )

    def _edit(self, offset: int, lines: list[str]) -> TextEdit:
        newline = newline_of(self.file.text)
        text = "".join(line + newline for line in lines)
        return self.context.workspace.edit(self.file.path, offset, offset, text)

    # ---- the result --------------------------------------------------------------------------------------------

    def put_in(self, copies: MatchingNodes, expected: ast.Module) -> None:
        """Adds the statements to the copy of the file's tree, for the comparison with the new tree."""
        if not self.imports:
            return
        if self.block is not None:
            copies.of(self.block).body.extend(self.imports)
            return
        source = f"if {self.test}: pass"
        if self.adds_type_checking:
            source = f"{_IMPORT_OF_TYPE_CHECKING}\n{source}"
        added = syntax_trees.parse(source).body
        block = added[-1]
        assert isinstance(block, ast.If)
        block.body[:] = self.imports
        expected.body[self.index : self.index] = added

    def check_never_run(
        self, new_context: AnalyzedWorkspace, new_file: SourceFile
    ) -> None:
        if not self.imports:
            return
        if self.block is not None:
            block = new_file.tree.body[self.file.tree.body.index(self.block)]
        else:
            block = new_file.tree.body[self.index + int(self.adds_type_checking)]
        assert isinstance(block, ast.If)
        if not is_type_checking(new_context, new_file, block.test):
            raise self._not_certain(f"what {self.test} means there is not certain")
        if self.block is None:
            name = self.test.partition(".")[0]
            symbol = Symbol(SymbolKind.BINDING, new_file.module_key, (), name)
            if not is_bound_above(new_context, symbol, block):
                raise self._not_certain(f"{name} is not certainly bound there")


def is_only_for_type_checkers(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> bool:
    """The module binds the name only under `if TYPE_CHECKING:`, so that it is not there while the program runs."""
    symbol = Symbol(SymbolKind.BINDING, file.module_key, (), name)
    bindings = [
        occurrence
        for occurrence in context.bindings.binding_occurrences_of(symbol)
        if occurrence.file == file.path
    ]
    return bool(bindings) and all(
        _is_under_type_checking(context, file, occurrence.node)
        for occurrence in bindings
    )


def _is_under_type_checking(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    parent = context.parents.of(file, node)
    while parent is not None:
        if isinstance(parent, ast.If) and node in parent.body:
            test = parent.test
            spelling = getattr(test, "attr", getattr(test, "id", None))
            if spelling in _NAMES_FOR_TYPE_CHECKERS or is_type_checking(
                context, file, test
            ):
                return True
        node, parent = parent, context.parents.of(file, parent)
    return False


def _bound_name(alias: ast.alias) -> str:
    return alias.asname or alias.name.partition(".")[0]


def _source_of(statement: ImportStatement, alias: ast.alias) -> tuple[object, ...]:
    """What the import binds the name to; `import a.b` and `import a.b as a` are not the same."""
    if isinstance(statement, ast.ImportFrom):
        return statement.level, statement.module, alias.name
    return alias.name, "." in alias.name and alias.asname is not None


def _text_of(statement: ImportStatement) -> str:
    names = ", ".join(
        alias.name if alias.asname is None else f"{alias.name} as {alias.asname}"
        for alias in statement.names
    )
    if isinstance(statement, ast.Import):
        return f"import {names}"
    return f"from {'.' * statement.level}{statement.module or ''} import {names}"


def _length_of_header(body: list[ast.stmt]) -> int:
    """How many statements the docstring and the imports at the top are."""
    first_after_docstring = int(
        isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
    )
    length = first_after_docstring
    while length < len(body) and isinstance(body[length], (ast.Import, ast.ImportFrom)):
        length += 1
    return length


def _is_plain_import(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.Import) or (
        isinstance(statement, ast.ImportFrom) and statement.module != "__future__"
    )


def _blank_lines_before(statement: ast.stmt) -> int:
    is_definition = isinstance(
        statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    )
    return 2 if is_definition else 1
