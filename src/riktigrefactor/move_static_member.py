"""Move Static Member: moves a `@staticmethod` or a literal class attribute from one closed class to another.

See docs/move-static-member.md. Every use of the member must be `Source.name`, which becomes `Target.name`.
The target class may be in another module of the workspace, or one that createTarget makes; then each file that uses the
member imports the target class, which is an import change (see allowImportChanges).
"""

from __future__ import annotations

import argparse
import ast
import copy
import re
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.class_namespaces import (
    lookup_in_a_class_that_may_not_be_plain,
    origin_of_expression,
)
from riktigrefactor.closed_classes import (
    symbol_of_class,
    why_class_definition_is_not_closed,
)
from riktigrefactor.convert_to_instance_method import check_dynamic_access
from riktigrefactor.dynamic_access import AnalyzedWorkspace, sys_modules_reads
from riktigrefactor.imports_of_another_file import (
    ambiguous_imports,
    file_that_a_new_import_may_mean,
    files_led_through,
)
from riktigrefactor.make_method_static import check_staticmethod_is_the_builtin
from riktigrefactor.module_import_effects import (
    imports_that_may_reach_by_another_module_name,
    may_read_attribute,
    module_imported_from,
    why_first_import_may_have_effects,
    workspace_makes_imports_lazy,
)
from riktigrefactor.module_window import code_that_may_use_before
from riktigrefactor.move_static_member_allow_list import (
    unsupported_class_body_statement,
    unsupported_syntax_in_method,
    unsupported_value,
)
from riktigrefactor.move_to_module import (
    files_imported_by,
    is_docstring,
    path_of_new_module,
)
from riktigrefactor.moved_code import MovedCodeCheck, moved_code_changed
from riktigrefactor.names_checked_by_types import type_or_pattern_looking_for
from riktigrefactor.names_in_build_files import build_file_mentioning, module_spelling
from riktigrefactor.names_in_strings import find_strings_naming_globals
from riktigrefactor.names_looked_up import NAMES_THE_LANGUAGE_LOOKS_UP
from riktigrefactor.names_of_test_frameworks import is_found_in_a_class
from riktigrefactor.names_set_from_outside import (
    star_import_that_may_bind,
    why_global_may_be_set_from_outside,
)
from riktigrefactor.objects_given_to_libraries import where_given_to_a_library
from riktigrefactor.protocol import (
    ALLOW_IMPORT_CHANGES_OPTION,
    ALLOW_OPEN_CLASS_OPTION,
    CREATE_TARGET_OPTION,
    Location,
    MoveStaticMemberRequest,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    returning_refusals,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import (
    AtCursor,
    RefactoringDescriptor,
    required_name,
)
from riktigrefactor.rename import imported_module_keys, module_may_run_as_main
from riktigrefactor.rename_codes import OPEN_CLASS_WARNING
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_files import imports_of, parts_of
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    statement_fills_its_lines,
    statement_start,
)
from riktigrefactor.strict_zip import zip_strict
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace

_STRING_WITH_SOURCE_TEXT_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
IMPORT_CHANGE_WARNING = "import-change"
_FUTURE_FEATURES_THAT_CHANGE_CODE = {"annotations", "barry_as_FLUFL"}
_KINDS_OF_NAME_THAT_STAY_VALID_IN_ANOTHER_MODULE = {
    SymbolKind.BUILTIN,
    SymbolKind.ATTRIBUTE,
    SymbolKind.KEYWORD_OF_BUILTIN,
    SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE,
}


class MoveStaticMemberCodes:
    """The refusal codes of Move Static Member (see refusal-codes.md)."""

    NOT_A_STATIC_MEMBER = "not-a-static-member"
    TARGET_NOT_USABLE = "target-not-usable"
    MEMBER_NAME_TAKEN = "member-name-taken"
    REFERENCE_NOT_MOVABLE = "reference-not-movable"
    MEMBER_NOT_MOVABLE = "member-not-movable"
    CLASS_NOT_CLOSED = "class-not-closed"
    NEW_IMPORT_NEEDED = "new-import-needed"
    IMPORT_CYCLE = "import-cycle"
    RE_EXPORT_POSSIBLE = "re-export-possible"
    SYNTAX_NOT_SUPPORTED = "syntax-not-supported"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


def _refuse(
    code: str,
    message: str,
    location: Location | None = None,
    suggestion: str | None = None,
) -> RefusalError:
    return RefusalError(code, message, location, suggestion)


@returning_refusals
def move_static_member(
    request: MoveStaticMemberRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    return _Move(workspace, request).run()


def _member_name_or_none(statement: ast.AST) -> str | None:
    if (
        isinstance(statement, ast.Assign)
        and len(statement.targets) == 1
        and isinstance(statement.targets[0], ast.Name)
    ):
        return statement.targets[0].id
    if isinstance(statement, _FUNCTION_NODES):
        return statement.name
    return None


def _is_member_named(statement: ast.AST, name: str | None) -> bool:
    return name is not None and _member_name_or_none(statement) == name


def _body_indentation(file: SourceFile, class_node: ast.ClassDef) -> str:
    first = statement_start(file, class_node.body[0])
    return file.text[
        file.line_start_offset(file.position_of_offset(first).line) : first
    ]


@dataclass(frozen=True)
class _NewImport:
    statement: ast.ImportFrom
    index: int
    """Where in the body of the module it goes."""
    offset: int
    may_be_first: bool
    """Whether it may be what runs the target module, rather than an import above it."""


class _Move:
    def __init__(self, workspace: Workspace, request: MoveStaticMemberRequest) -> None:
        self.request = request
        self.allow_import_changes = request.allow_import_changes
        self.warnings: list[RefactoringWarning] = []
        source = workspace.file(request.file)
        module_part, _, self.target_class_name = request.target.rpartition(".")
        self.creates_target = False
        if module_part == "" or module_part == source.module_name:
            target_module_name = source.module_name
        elif module_part in workspace.modules:
            target_module_name = module_part
        elif request.create_target:
            self.creates_target = True
            target_module_name = module_part
            path = path_of_new_module(workspace, source, module_part)
            workspace = workspace.with_texts({path: ""})
        else:
            raise _refuse(
                MoveStaticMemberCodes.TARGET_NOT_USABLE,
                f"The module {module_part} is not in the workspace.",
                None,
                f"To create it next to {source.path}, set the option {CREATE_TARGET_OPTION} (--create-target).",
            )
        self.workspace = workspace
        self.context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
        self.source = workspace.file(request.file)
        if self.creates_target:
            self.target_module_name = module_part
            self.target = workspace.modules[module_part]
        elif (
            target_module_name is None or target_module_name == self.source.module_name
        ):
            self.target_module_name = self.source.module_name
            self.target = self.source
        else:
            self.target_module_name = target_module_name
            self.target = workspace.modules[target_module_name]
        self.member, self.source_class = self._member_at(
            self.source.offset_of_position(request.position)
        )
        self.location = self.source.location_of_node(self.member)
        self.name = _member_name_or_none(self.member)
        self.is_cross_file = self.target is not self.source

    # --- finding things

    def refuse(
        self,
        code: str,
        why: str,
        where: Location | None = None,
        suggestion: str | None = None,
    ) -> RefusalError:
        return _refuse(code, why, where or self.location, suggestion)

    def _class_named_by(
        self, file: SourceFile, name: ast.Name
    ) -> tuple[ast.ClassDef, SourceFile] | None:
        origin = origin_of_expression(self.context, file, name)
        if origin is None:
            return None
        definitions = self.context.bindings.binding_occurrences_of(origin)
        if len(definitions) != 1 or not isinstance(definitions[0].node, ast.ClassDef):
            return None
        defining_file = self.context.file(definitions[0].file)
        if definitions[0].node not in defining_file.tree.body:
            return None
        return definitions[0].node, defining_file

    def _member_at(self, offset: int) -> tuple[ast.stmt, ast.ClassDef]:
        file = self.source
        at_cursor = self.context.bindings.occurrences_at_cursor(file.path, offset)
        if not at_cursor:
            raise _refuse(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
        cursor = at_cursor[0]
        not_a_member = _refuse(
            MoveStaticMemberCodes.NOT_A_STATIC_MEMBER,
            "The cursor is not on a @staticmethod, a class attribute assigned once with =, or a use of one as "
            "Class.name, in a class at the top level of this file.",
        )
        if cursor.file != file.path:
            raise not_a_member
        node = cursor.node
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            found = self._class_named_by(file, node.value)
            if found is None or found[1] is not file:
                raise not_a_member
            statements = [s for s in found[0].body if _is_member_named(s, node.attr)]
            if len(statements) != 1:
                raise not_a_member
            return statements[0], found[0]
        statement = node
        if isinstance(node, ast.Name):
            statement = self.context.parents.of(file, node)
        parent = self.context.parents.of(file, statement)
        if (
            isinstance(parent, ast.ClassDef)
            and statement in parent.body
            and parent in file.tree.body
        ):
            if _is_member_named(statement, _member_name_or_none(statement)):
                return statement, parent
        raise not_a_member

    def _target_class(self) -> ast.ClassDef | None:
        """None when createTarget makes the module."""
        if self.creates_target:
            return None

        def not_usable(why: str) -> RefusalError:
            return self.refuse(
                MoveStaticMemberCodes.TARGET_NOT_USABLE,
                f"The target {self.request.target} {why}.",
            )

        if self.target.is_package_initializer:
            raise not_usable("is a package, not a module")
        classes = [
            s
            for s in self.target.tree.body
            if isinstance(s, ast.ClassDef) and s.name == self.target_class_name
        ]
        if len(classes) != 1:
            raise not_usable(
                f"has no class {self.target_class_name} defined once at the top level"
            )
        if classes[0] is self.source_class:
            raise not_usable("is the class the member is already in")
        return classes[0]

    # --- the run

    def run(self) -> Result:
        name = self.name
        member_symbol = self._symbol_of_member()
        self._check_member_can_move(member_symbol)
        target_class = self._target_class()
        self._check_strings_naming_the_classes(target_class)
        self._check_classes_are_closed(target_class)
        member = self.member
        if isinstance(member, _FUNCTION_NODES):
            check_staticmethod_is_the_builtin(
                self.context, self.source, self.source_class, self.location
            )
            if self.is_cross_file:
                self._check_module_means_the_same_to(member)
        if self.is_cross_file:
            self._check_neither_module_replaces_its_builtins()
        if target_class is not None:
            check_staticmethod_is_the_builtin(
                self.context, self.target, target_class, self.location
            )
        self._check_lazy_imports()
        if not self.is_cross_file and self.source.tree.body.index(
            target_class
        ) > self.source.tree.body.index(self.source_class):
            raise self.refuse(
                MoveStaticMemberCodes.TARGET_NOT_USABLE,
                f"{target_class.name} is defined after {self.source_class.name}, so a use of the member could run "
                "before the target exists.",
            )
        self._check_name_is_free()
        if target_class is not None:
            self._check_target_body_does_not_read_the_name(target_class)
        references = self._references(target_class)
        check_dynamic_access(self.context, member_symbol, name)
        self._check_uses_have_the_source_class(references)
        self._check_no_star_import_binds_the_classes(references)
        self._check_no_metaclass_looks_up_the_classes(references)
        self._check_no_import_may_mean_another_file(references)
        if self.is_cross_file:
            self._check_source_module_runs_once(references)
        if self.is_cross_file:
            self._check_member_needs_nothing_from_its_module()
            self._check_nothing_exports_the_classes(target_class)
        imports_to_add = self._imports_to_add(references)
        edits = self._edits(references, imports_to_add, target_class)
        new_workspace = verify_edits(
            self.workspace, edits, edited_regions_are_rewritten=True
        )
        self._check_import_changes_are_unobservable(new_workspace, imports_to_add)
        self._verify_new_trees(new_workspace, references, imports_to_add, target_class)
        moved = warnings_about(
            self.context,
            member_symbol,
            f"would not find it there: it is now in {self.request.target}",
        )
        return Success(self.workspace.root_text, tuple(edits), (*self.warnings, *moved))

    def _symbol_of_member(self) -> Symbol:
        module = self.context.bindings.module_of_file(self.source.path)
        node = self.member
        if isinstance(self.member, ast.Assign):
            node = self.member.targets[0]
        return [
            o
            for o in module.occurrences_of_node(node)
            if o.role is not OccurrenceRole.READ
        ][0].symbol

    def _check_member_can_move(self, member_symbol: Symbol) -> None:
        name, member, source_class, file = (
            self.name,
            self.member,
            self.source_class,
            self.source,
        )

        def refuse(code: str, why: str, where: Location | None = None) -> RefusalError:
            return self.refuse(code, f"{name} {why}.", where)

        if name.startswith("__"):
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "has a private or special name, which Python mangles or looks up by spelling",
            )
        if name in NAMES_THE_LANGUAGE_LOOKS_UP:
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "has a name that Python looks up on files, generators, and mappings, as in print(file=...)",
            )
        named = build_file_mentioning(
            self.workspace.build_files, name, module_spelling(file)
        )
        if named is not None:
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                f"is mentioned with its module by {named.path}, which may name it",
                named.location_of(name),
            )
        looking = type_or_pattern_looking_for(self.context, {name})
        if looking is not None:
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                f"may be looked for by {looking[0]}",
                looking[1],
            )
        occurrences = self.context.bindings.occurrences_of(member_symbol)
        if (
            sum(1 for s in source_class.body if _is_member_named(s, name)) != 1
            or len(self.context.bindings.binding_occurrences_of(member_symbol)) != 1
        ):
            raise refuse(
                MoveStaticMemberCodes.NOT_A_STATIC_MEMBER,
                "is not bound exactly once in the class",
            )
        if len(occurrences) != 1:
            raise refuse(
                MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE,
                "is used by its bare name in the class body",
            )
        if not statement_fills_its_lines(file, member):
            raise _refuse(
                RefusalCodes.INVALID_SELECTION,
                "The member does not fill its own lines.",
                self.location,
            )
        if len(source_class.body) == 1:
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "is the only statement of its class, which would be left empty",
            )
        if isinstance(member, _FUNCTION_NODES) and is_found_in_a_class(name):
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "has a name that unittest looks up in test classes, and runs",
            )
        following = source_class.body[1]
        if member is source_class.body[0] and is_docstring(following):
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "is before a string that would become the docstring of the class",
                file.location_of_node(following),
            )
        if isinstance(member, ast.Assign):
            if unsupported_value(member.value) is not None:
                raise refuse(
                    MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                    "has a value that is not a literal, so moving it could change when it is evaluated or what its "
                    "names mean",
                )
            return
        is_plain_static = (
            isinstance(member, _FUNCTION_NODES)
            and len(member.decorator_list) == 1
            and isinstance(member.decorator_list[0], ast.Name)
            and member.decorator_list[0].id == "staticmethod"
        )
        if not is_plain_static:
            raise refuse(
                MoveStaticMemberCodes.NOT_A_STATIC_MEMBER,
                "is not decorated with only @staticmethod; a method with no decorator takes its receiver and is not "
                "static, so use Make Method Static first",
            )
        arguments = member.args
        all_arguments = [
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
            arguments.vararg,
            arguments.kwarg,
        ]
        defaults = [
            *arguments.defaults,
            *(d for d in arguments.kw_defaults if d is not None),
        ]
        if (
            getattr(member, "type_params", None)
            or member.returns is not None
            or any(a is not None and a.annotation is not None for a in all_arguments)
            or not all(isinstance(default, ast.Constant) for default in defaults)
        ):
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "has an annotation, type parameter or non-constant default, which would be evaluated at another time",
            )
        for node in ast.walk(member):
            used = []
            if not isinstance(node, ast.Constant):
                values = [value for _, value in ast.iter_fields(node)]
                used = [
                    v
                    for value in values
                    for v in (value if isinstance(value, list) else [value])
                    if isinstance(v, str)
                ]
            if isinstance(node, ast.Global):
                used.append("global")
            if any(
                unicodedata.normalize("NFKC", u) in ("super", "__class__", "global")
                or (u.startswith("__") and not u.endswith("__"))
                for u in used
            ):
                raise refuse(
                    MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                    "uses super, __class__, global, or a private name, which depend on the class or the class's name",
                    file.location_of_node(node) if hasattr(node, "lineno") else None,
                )
        unsupported = unsupported_syntax_in_method(member)
        if unsupported is not None:
            raise refuse(
                MoveStaticMemberCodes.SYNTAX_NOT_SUPPORTED,
                f"contains {type(unsupported).__name__}, which Move Static Member does not support",
            )

    def _check_module_means_the_same_to(self, method: ast.AST) -> None:
        """Builtins and `__future__` features are the same in the target's module. Other globals are refused elsewhere."""

        def future_features(file: SourceFile) -> set[str]:
            return {
                alias.name
                for statement in file.tree.body
                if isinstance(statement, ast.ImportFrom)
                and statement.module == "__future__"
                for alias in statement.names
            } & _FUTURE_FEATURES_THAT_CHANGE_CODE

        if future_features(self.source) != future_features(self.target):
            raise self.refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "The two modules have different `from __future__` imports, which change what the method's code means.",
            )
        target_globals = self.context.bindings.module_of_file(
            self.target.path
        ).module_level_names
        source_module = self.context.bindings.module_of_file(self.source.path)
        checked: set[str] = set()
        for node in ast.walk(method):
            for occurrence in source_module.occurrences_of_node(node):
                if (
                    occurrence.symbol.kind is SymbolKind.BUILTIN
                    and occurrence.source_name in target_globals
                ):
                    raise self.refuse(
                        MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                        f"{self.name} uses the builtin {occurrence.source_name}, which {self.target.path} defines itself.",
                        self.source.location_of_node(node),
                    )
                if (
                    occurrence.symbol.kind is SymbolKind.BUILTIN
                    and occurrence.source_name not in checked
                ):
                    checked.add(occurrence.source_name)
                    self._check_builtin_is_no_global_at_run_time(occurrence.source_name)

    def _check_neither_module_replaces_its_builtins(self) -> None:
        """A module that binds `__builtins__` looks up every builtin in what it binds, so a builtin in the moved code
        may mean another object, including those that import statements and class statements look up.
        """
        uses = [
            node
            for node in ast.walk(self.member)
            if isinstance(node, (ast.Import, ast.ImportFrom, ast.ClassDef))
            or any(
                o.symbol.kind is SymbolKind.BUILTIN
                for o in self.context.bindings.module_of_file(
                    self.source.path
                ).occurrences_of_node(node)
            )
        ]
        if not uses:
            return
        for file in (self.source, self.target):
            if (
                "__builtins__"
                in self.context.bindings.module_of_file(file.path).module_level_names
            ):
                why, location = f"{file.path} binds __builtins__", None
            else:
                found = why_global_may_be_set_from_outside(
                    self.context, file, "__builtins__"
                )
                if found is None:
                    continue
                why, location = f"{found[0]}, in {file.path}", found[1]
            raise self.refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                f"{self.name} uses builtins, which may be other objects in one of the modules: {why}.",
                location or self.source.location_of_node(uses[0]),
            )

    def _check_builtin_is_no_global_at_run_time(self, name: str) -> None:
        """A global that other code or a star import gives either module would hide the builtin there, not in both."""
        for file in (self.source, self.target):
            if any(
                use.kind == "star-import"
                for use in self.context.bindings.module_of_file(
                    file.path
                ).dynamic_name_uses
            ):
                raise self.refuse(
                    MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                    f"{self.name} uses the builtin {name}, which a star import in {file.path} may hide.",
                )
            found = why_global_may_be_set_from_outside(self.context, file, name)
            if found is not None:
                why, location = found
                raise self.refuse(
                    MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                    f"{self.name} uses the builtin {name}, which a global of {file.path} may hide: {why}.",
                    location,
                )

    def _check_lazy_imports(self) -> None:
        """A lazy import runs its module at the first use of a name that it binds, which the move would change."""
        lazy_file = workspace_makes_imports_lazy(self.workspace)
        if lazy_file is not None:
            raise self.refuse(
                MoveStaticMemberCodes.SYNTAX_NOT_SUPPORTED,
                f"{lazy_file.path} uses __lazy_modules__ or sys.set_lazy_imports, so an import may run its module at the first "
                "use, which the move would change.",
            )
        for file in self.workspace.files.values():
            for node in ast.walk(file.tree):
                if getattr(node, "is_lazy", False) and self._may_import_the_classes(
                    file, node
                ):
                    raise self.refuse(
                        MoveStaticMemberCodes.SYNTAX_NOT_SUPPORTED,
                        "A lazy import of the source or target module runs it at its first use, which the move would change.",
                        file.location_of_node(node),
                    )

    def _may_import_the_classes(
        self, file: SourceFile, statement: ast.Import | ast.ImportFrom
    ) -> bool:
        modules = {self.source.module_name, self.target_module_name}
        names = {alias.name for alias in statement.names}
        if isinstance(statement, ast.ImportFrom):
            module = module_imported_from(file, statement)
            names = {module, *(f"{module}.{name}" for name in names)}
        if any(
            f"{module}.".startswith(f"{name}.") for module in modules for name in names
        ):
            return True
        bindings = self.context.bindings
        return any(
            origin.module in modules
            for alias in statement.names
            for occurrence in bindings.module_of_file(file.path).occurrences_of_node(
                alias
            )
            for origin in bindings.possible_origins_of(occurrence.symbol)
        )

    def _check_strings_naming_the_classes(
        self, target_class: ast.ClassDef | None
    ) -> None:
        """`mock.patch("lib.Order")` replaces a class: the uses of the member then find another one."""
        symbols = [symbol_of_class(self.context, self.source, self.source_class)]
        if target_class is not None:
            symbols.append(symbol_of_class(self.context, self.target, target_class))
        for found in find_strings_naming_globals(
            self.context, symbols, member=self.name
        ):
            raise self.refuse(
                MoveStaticMemberCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{found.description} may reach {self.name} or replace one of the classes by its spelling.",
                found.location,
            )

    def _check_uses_have_the_source_class(
        self, references: list[tuple[SourceFile, ast.Name]]
    ) -> None:
        """No use relies on the `NameError` that it gets while the source class is not defined or not imported."""
        bindings = self.context.bindings
        for file in {file.path: file for file, _ in references}.values():
            receivers = [receiver for f, receiver in references if f is file]
            definition = self.source_class
            if file is not self.source:
                definition = self._import_of_the_source_class(file, receivers)
                if definition is None:
                    continue
                for name in sorted({receiver.id for receiver in receivers}):
                    found = why_global_may_be_set_from_outside(self.context, file, name)
                    if found is not None:
                        raise self.refuse(
                            MoveStaticMemberCodes.CLASS_NOT_CLOSED,
                            f"{name} in {file.path} may become another class: {found[0]}.",
                            found[1],
                        )
            early = code_that_may_use_before(self.context, file, receivers, definition)
            if early is not None:
                raise self.refuse(
                    MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE,
                    f"This may use {self.source_class.name}.{self.name} before {self.source_class.name} is defined, which fails "
                    "now and would not after the move.",
                    file.location_of_node(early),
                )
        symbols = [symbol_of_class(self.context, self.source, self.source_class)]
        if not self.creates_target:
            symbols.append(
                symbol_of_class(self.context, self.target, self._target_class())
            )
        for symbol in symbols:
            for occurrence in bindings.occurrences_with_origin(symbol):
                if occurrence.role in (
                    OccurrenceRole.DELETE,
                    OccurrenceRole.ATTRIBUTE_DELETE,
                ):
                    raise self.refuse(
                        MoveStaticMemberCodes.CLASS_NOT_CLOSED,
                        f"The name {occurrence.source_name} is deleted, so a use of it can fail.",
                        self.context.file(occurrence.file).location_of_offsets(
                            occurrence.start_offset, occurrence.end_offset
                        ),
                    )

    def _check_no_star_import_binds_the_classes(
        self, references: list[tuple[SourceFile, ast.Name]]
    ) -> None:
        """A star import after the class, or after its import, could give the name to another class."""
        source_symbol = symbol_of_class(self.context, self.source, self.source_class)
        importers = [
            self.context.file(o.file)
            for o in self.context.bindings.occurrences_with_origin(source_symbol)
        ]
        files = {
            file.path: file
            for file in (
                self.source,
                self.target,
                *importers,
                *(file for file, _ in references),
            )
        }
        for file in files.values():
            for name in (self.source_class.name, self.target_class_name):
                where = star_import_that_may_bind(self.context, file, name)
                if where is not None:
                    raise self.refuse(
                        MoveStaticMemberCodes.CLASS_NOT_CLOSED,
                        f"This import takes every name of a module, so {name} in {file.path} may become another class.",
                        where,
                    )

    def _check_no_metaclass_looks_up_the_classes(
        self, references: list[tuple[SourceFile, ast.Name]]
    ) -> None:
        occurrences = [
            occurrence
            for file, receiver in references
            for occurrence in self.context.bindings.module_of_file(
                file.path
            ).occurrences_of_node(receiver)
        ]
        where = lookup_in_a_class_that_may_not_be_plain(self.context, occurrences)
        if where is not None:
            raise self.refuse(
                MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE,
                f"This class body would look up {self.target_class_name}, and the metaclass of the class may have __prepare__, "
                "which can answer a name by its spelling.",
                where,
            )

    def _check_no_import_may_mean_another_file(
        self, references: list[tuple[SourceFile, ast.Name]]
    ) -> None:
        receivers = [
            o
            for file, r in references
            for o in self.context.bindings.module_of_file(
                file.path
            ).occurrences_of_node(r)
        ]
        files = files_led_through(self.context, receivers) | {
            self.source.path,
            self.target.path,
        }
        for found in ambiguous_imports(self.context):
            if found.file.path in files or found.other.path in files:
                raise self.refuse(
                    RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                    f"This import may mean {found.file.path}, or {found.other.path} {found.when}.",
                    found.importer.location_of_node(found.statement),
                )

    def _import_of_the_source_class(
        self, file: SourceFile, receivers: list[ast.Name]
    ) -> ast.stmt | None:
        """The import at the top of the module that gives every use its class.

        None when each use is after an import in its own function; other imports might not have run, and are refused.
        """
        module = self.context.bindings.module_of_file(file.path)
        found: ast.stmt | None = None
        for receiver in receivers:
            [use] = module.occurrences_of_node(receiver)
            for binding in self.context.bindings.binding_occurrences_of(use.symbol):
                statement = self.context.parents.of(file, binding.node)
                holder = self.context.parents.of(file, statement)
                if holder is file.tree:
                    found = statement
                elif (
                    holder is not use.scope.node
                    or file.end_offset(statement) > use.start_offset
                ):
                    raise self.refuse(
                        MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE,
                        f"This import of {self.source_class.name} might not have run when {self.name} is used.",
                        file.location_of_node(statement),
                    )
        return found

    def _check_source_module_runs_once(
        self, references: list[tuple[SourceFile, ast.Name]]
    ) -> None:
        """A module that is both the script and imported has two classes, each with its own value of the attribute."""
        module_key = self.source.module_key
        runs_twice = module_may_run_as_main(
            self.context, module_key
        ) and module_key in imported_module_keys(self.context)
        if not runs_twice or not isinstance(self.member, ast.Assign):
            return
        is_mutable = any(
            isinstance(node, (ast.List, ast.Set, ast.Dict))
            for node in ast.walk(self.member.value)
        )
        is_rebound = any(
            isinstance(attribute, ast.Attribute)
            and not isinstance(attribute.ctx, ast.Load)
            for attribute in (
                self.context.parents.of(file, receiver) for file, receiver in references
            )
        )
        if is_mutable or is_rebound:
            raise self.refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                f"{self.source.path} may run both as the script and as an imported module, so {self.name} can have two values "
                "that change apart from each other.",
            )

    def _check_classes_are_closed(self, target_class: ast.ClassDef | None) -> None:
        for class_node, file in (
            (self.source_class, self.source),
            (target_class, self.target),
        ):
            if class_node is None:
                continue
            why = why_class_definition_is_not_closed(self.context, file, class_node)
            if why is not None:
                raise self.refuse(
                    MoveStaticMemberCodes.CLASS_NOT_CLOSED,
                    f"{class_node.name} {why}, so a subclass or another object might change which {self.name} is found.",
                    file.location_of_node(class_node),
                )
            given = where_given_to_a_library(
                self.context, file, class_node, {self.name}
            )
            if given is not None:
                message = f"{given[0]} gets {class_node.name} or an object of it, and may look for {self.name} on it by name"
                if not self.request.allow_open_class:
                    raise self.refuse(
                        MoveStaticMemberCodes.CLASS_NOT_CLOSED,
                        f"{message}.",
                        given[1],
                        f"To move it anyway, which can change behavior, set the option {ALLOW_OPEN_CLASS_OPTION} "
                        "(--allow-open-class).",
                    )
                self.warnings.append(
                    RefactoringWarning(
                        OPEN_CLASS_WARNING,
                        f"{message}; the move can change that.",
                        given[1],
                    )
                )
            unsupported: ast.AST | None = unsupported_class_body_statement(class_node)
            if getattr(class_node, "type_params", None):
                unsupported = class_node
            if unsupported is not None:
                what = (
                    "type parameters"
                    if unsupported is class_node
                    else f"a {type(unsupported).__name__} statement"
                )
                raise self.refuse(
                    MoveStaticMemberCodes.SYNTAX_NOT_SUPPORTED,
                    f"{class_node.name} has {what}, which Move Static Member does not support.",
                    file.location_of_node(unsupported),
                )

    def _check_name_is_free(self) -> None:
        for module in self.context.bindings.modules.values():
            for scope in module.scopes:
                if (
                    scope.kind is ScopeKind.CLASS
                    and scope.node is not self.source_class
                    and self.name in scope.bound_names
                ):
                    raise self.refuse(
                        MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                        f"A class body binds {self.name}, which the moved member could hide or be hidden by.",
                        module.file.location_of_node(scope.node),
                    )
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if (
                    isinstance(node, newer_syntax.MatchClass)
                    and self.name in node.kwd_attrs
                ):
                    raise self.refuse(
                        MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                        f"A class pattern matches an attribute named {self.name}.",
                        file.location_of_node(node),
                    )

    def _check_target_body_does_not_read_the_name(
        self, target_class: ast.ClassDef
    ) -> None:
        """A name read in the scope of the class may mean the member once the class has it, as in an annotation, which is
        evaluated when it is read.
        """
        for node in _nodes_in_the_scope_of(target_class):
            if isinstance(node, ast.Name) and node.id == self.name:
                raise self.refuse(
                    MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                    f"The body of {target_class.name} reads the name {self.name}, which would mean the moved member "
                    "where it reads it in the scope of the class.",
                    self.target.location_of_node(node),
                )

    def _references(
        self, target_class: ast.ClassDef | None
    ) -> list[tuple[SourceFile, ast.Name]]:
        """The `Source` in each `Source.name`; refuses any other use of an attribute with the name."""
        name = self.name
        module_of = self.context.bindings.module_of_file
        references = []
        occurrences = [
            o
            for o in self.context.bindings.occurrences
            if o.symbol.kind is SymbolKind.ATTRIBUTE and o.symbol.name == name
        ]
        for occurrence in sorted(occurrences, key=lambda o: (o.file, o.start_offset)):
            use_file = self.context.file(occurrence.file)
            where = use_file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )

            def not_movable(why: str) -> RefusalError:
                return _refuse(
                    MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE,
                    f"This use of {name} {why}.",
                    where,
                )

            receiver = occurrence.node.value
            found = None
            if isinstance(receiver, ast.Name):
                found = self._class_named_by(use_file, receiver)
                source_class = symbol_of_class(
                    self.context, self.source, self.source_class
                )
                if (
                    found is None
                    and source_class
                    in self.context.bindings.meanings.of_expression(
                        use_file, receiver
                    ).possible
                ):
                    raise _refuse(
                        MoveStaticMemberCodes.CLASS_NOT_CLOSED,
                        f"{receiver.id} may be the class {self.source_class.name} or something else: an import, an assignment, "
                        "or other code can give it another value.",
                        where,
                    )
            if found is None or found[0] is not self.source_class:
                raise not_movable(
                    f"is not written {self.source_class.name}.{name}: a reference through an instance, self, cls or "
                    "another expression might find a subclass's or an instance's attribute instead"
                )
            if (
                target_class is not None
                and use_file is self.target
                and use_file is not self.source
            ):
                if use_file.start_offset(receiver) < use_file.end_offset(target_class):
                    raise not_movable(f"is before {target_class.name} is defined")
            node = self.context.parents.of(use_file, occurrence.node)
            module = module_of(use_file.path)
            while node is not None:
                if isinstance(node, _STRING_WITH_SOURCE_TEXT_NODES):
                    raise not_movable(
                        "is inside an f-string or template string, which can show its source text"
                    )
                scope = module.scope_of(node)
                type_parameters = {
                    parameter.name for parameter in getattr(node, "type_params", [])
                }
                if self.target_class_name in type_parameters or (
                    scope is not None
                    and node is not use_file.tree
                    and self.target_class_name in scope.bound_names
                ):
                    raise not_movable(
                        f"is in a scope that binds {self.target_class_name}, which would hide the target"
                    )
                node = self.context.parents.of(use_file, node)
            references.append((use_file, receiver))
        return references

    def _check_member_needs_nothing_from_its_module(self) -> None:
        if isinstance(self.member, ast.Assign):
            return
        start, end = (
            self.source.start_offset(self.member),
            self.source.end_offset(self.member),
        )
        for occurrence in self.context.bindings.occurrences_in_file(self.source.path):
            if occurrence.start_offset < start or occurrence.end_offset > end:
                continue
            if (
                occurrence.symbol.kind
                in _KINDS_OF_NAME_THAT_STAY_VALID_IN_ANOTHER_MODULE
            ):
                continue
            if occurrence.symbol.kind is SymbolKind.BINDING and occurrence.symbol.scope:
                continue
            raise self.refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                f"{self.name} uses {occurrence.source_name}, which means something in {self.source.path} that the target "
                "module might not have.",
                self.source.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )

    def _check_nothing_exports_the_classes(
        self, target_class: ast.ClassDef | None
    ) -> None:
        modules = {self.source.module_name, self.target_module_name}
        for file in self.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.ImportFrom) and any(
                    a.name == "*" for a in node.names
                ):
                    if module_imported_from(file, node) in modules:
                        raise self.refuse(
                            MoveStaticMemberCodes.RE_EXPORT_POSSIBLE,
                            "This import takes every name of a module that holds one of the classes, so it may "
                            "re-export it.",
                            file.location_of_node(node),
                        )
        for file in (self.source, self.target):
            for statement in file.tree.body:
                targets = []
                if isinstance(statement, ast.Assign):
                    targets = statement.targets
                elif isinstance(statement, (ast.AnnAssign, ast.AugAssign)):
                    targets = [statement.target]
                if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
                    raise self.refuse(
                        MoveStaticMemberCodes.RE_EXPORT_POSSIBLE,
                        f"{file.path} defines __all__, which lists what it exports.",
                        file.location_of_node(statement),
                    )
        checks = [(self.source, self.source_class.name)]
        if target_class is not None:
            checks.append((self.target, target_class.name))
        for file, class_name in checks:
            for other, statement in imports_that_may_reach_by_another_module_name(
                self.workspace, file, class_name
            ):
                raise self.refuse(
                    RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                    f"This import may reach {class_name} of {file.path} by a shorter module name, as when a directory "
                    "above it is an import root, which Move Static Member cannot follow.",
                    other.location_of_node(statement),
                )

    # --- imports

    def _import_of_target_module_before(
        self, file: SourceFile, first_use: int
    ) -> ast.stmt | None:
        """The first statement of the module that always imports the target module, if it is before the first use."""
        for statement in file.tree.body:
            if file.end_offset(statement) > first_use or getattr(
                statement, "is_lazy", False
            ):
                continue
            is_import_from = isinstance(
                statement, ast.ImportFrom
            ) and module_imported_from(file, statement)
            is_import = isinstance(statement, ast.Import) and any(
                a.name == self.target_module_name for a in statement.names
            )
            if is_import or is_import_from == self.target_module_name:
                return statement
        return None

    def _imports_target_class_before(self, file: SourceFile, first_use: int) -> bool:
        for statement in file.tree.body:
            if (
                isinstance(statement, ast.ImportFrom)
                and module_imported_from(file, statement) == self.target_module_name
                and file.end_offset(statement) <= first_use
                and not getattr(statement, "is_lazy", False)
                and any(
                    a.name == self.target_class_name and a.asname is None
                    for a in statement.names
                )
            ):
                return True
        return False

    def _imports_to_add(
        self, references: list[tuple[SourceFile, ast.Name]]
    ) -> dict[str, _NewImport]:
        """The `from target import Target` that each file other than the target needs, by path."""
        if not self.is_cross_file:
            return {}
        reached = files_imported_by(self.workspace, self.target)
        imports: dict[str, _NewImport] = {}
        for file, receiver in references:
            if file is self.target or file.path in imports:
                continue
            first_use = min(file.start_offset(r) for f, r in references if f is file)
            if self._imports_target_class_before(file, first_use):
                continue
            if self.target_class_name in self.context.bindings.module_of_file(
                file.path
            ).scope_of(file.tree).bound_names or any(
                isinstance(node, ast.Name) and node.id == self.target_class_name
                for node in ast.walk(file.tree)
            ):
                raise self.refuse(
                    MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                    f"{file.path} already uses the name {self.target_class_name}, so it cannot import the target by "
                    "that name.",
                    file.location_of_node(receiver),
                )
            self._check_nothing_uses_the_new_global(file)
            if file.path in reached:
                raise self.refuse(
                    MoveStaticMemberCodes.IMPORT_CYCLE,
                    f"{self.target_module_name} imports, perhaps indirectly, {file.path}, which would now import it: "
                    "an import cycle.",
                    file.location_of_node(receiver),
                )
            if self.target.path in reached:
                raise self.refuse(
                    MoveStaticMemberCodes.IMPORT_CYCLE,
                    f"{self.target_module_name} imports itself through other modules, so a new import of it in {file.path} "
                    "can change which module of the cycle runs first.",
                    file.location_of_node(receiver),
                )
            self._check_no_star_import_of(file, self.target_class_name)
            self._check_module_name_of_target_works(file)
            self._check_import_does_not_bind_over_a_package_global(file, first_use)
            statement = syntax_trees.parse(
                f"from {self.target_module_name} import {self.target_class_name}"
            ).body[0]
            existing = self._import_of_target_module_before(file, first_use)
            index, offset = self._import_position(file, existing)
            imports[file.path] = _NewImport(statement, index, offset, existing is None)
        return imports

    def _check_nothing_uses_the_new_global(self, file: SourceFile) -> None:
        """The import gives the file's module a global, which code elsewhere may set, or look for on the module."""
        bindings = self.context.bindings
        name = self.target_class_name
        users = [
            self.context.file(o.file).location_of_offsets(o.start_offset, o.end_offset)
            for o in bindings.occurrences_of(
                Symbol(SymbolKind.UNRESOLVED_NAME, file.module_key, (), name)
            )
        ]
        for other in self.workspace.files.values():
            users += [
                other.location_of_node(node)
                for node in ast.walk(other.tree)
                if isinstance(node, ast.Call) and may_read_attribute(node, name)
            ]
        if users:
            raise self.refuse(
                MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                f"{file.path} would import {name}, and this may use {name} as a global of its module already.",
                users[0],
            )

    def _check_module_name_of_target_works(self, file: SourceFile) -> None:
        """Some import shows that the directory we take for the import root is one; relative imports do not show it."""
        found = file_that_a_new_import_may_mean(self.context, file, self.target)
        if found is not None:
            other, when = found
            raise self.refuse(
                RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                f"{file.path} would import {self.target_module_name}, which means {other.path} {when}.",
            )
        if self.is_shown_to_be_importable(self.target):
            return
        raise self.refuse(
            RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
            f"{file.path} would import {self.target_module_name}, but no file shows that {self.target.path} can be imported "
            "by that name; its import root may be another directory.",
        )

    def _check_import_does_not_bind_over_a_package_global(
        self, file: SourceFile, first_use: int
    ) -> None:
        """The first import of `p.b` binds `b` in `p`, which the package may use for something else, or as a builtin."""
        if self._import_of_target_module_before(file, first_use) is not None:
            return
        parts = self.target_module_name.split(".")
        for length in range(1, len(parts)):
            package = self.workspace.modules.get(".".join(parts[:length]))
            name = parts[length]
            if package is None or self._runs_first(
                package, ".".join(parts[: length + 1]), name
            ):
                continue
            bound = self.context.bindings.module_of_file(
                package.path
            ).module_level_names
            uses = [
                n
                for n in ast.walk(package.tree)
                if isinstance(n, ast.Name) and n.id == name
            ]
            if name in bound or uses:
                raise self.refuse(
                    MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                    f"{file.path} would import {self.target_module_name}, which binds {name} in {package.path}, where that name "
                    "already means something else.",
                    package.location_of_node(uses[0]) if uses else None,
                )
            self._check_no_star_import_of(package, name)

    def _runs_first(self, package: SourceFile, submodule: str, name: str) -> bool:
        """Whether the package itself imports the submodule before anything uses the name, so a later import binds nothing."""
        for statement in package.tree.body:
            imported = set()
            if isinstance(statement, ast.Import):
                imported = {alias.name for alias in statement.names}
            elif isinstance(statement, ast.ImportFrom):
                module = module_imported_from(package, statement)
                imported = {
                    module,
                    *(f"{module}.{alias.name}" for alias in statement.names),
                }
            if any(f"{other}.".startswith(f"{submodule}.") for other in imported):
                return True
            if any(
                getattr(node, "id", getattr(node, "name", None)) == name
                for node in ast.walk(statement)
            ):
                return False
        return False

    def is_shown_to_be_importable(self, target: SourceFile) -> bool:
        def root_and_package(file: SourceFile) -> tuple[str, str]:
            name = file.module_name or ""
            length = len(parts_of(file.path)) - name.count(".") - 1
            return "/".join(parts_of(file.path)[:length]), name.partition(".")[
                0
            ] if "." in name else ""

        root, package = root_and_package(target)
        for file in self.workspace.files.values():
            for name in imports_of(file.path, file.tree).absolute:
                imported = self.workspace.modules.get(name)
                if imported is None:
                    continue
                imported_root, imported_package = root_and_package(imported)
                if imported_root == root and package in (
                    "",
                    imported_package,
                    imported.module_name,
                ):
                    return True
        return False

    def _check_no_star_import_of(self, file: SourceFile, name: str) -> None:
        for other in self.workspace.files.values():
            for node in ast.walk(other.tree):
                if isinstance(node, ast.ImportFrom) and any(
                    a.name == "*" for a in node.names
                ):
                    if module_imported_from(other, node) == file.module_name:
                        raise self.refuse(
                            MoveStaticMemberCodes.RE_EXPORT_POSSIBLE,
                            f"This import takes every name of {file.path}, which would gain {name}.",
                            other.location_of_node(node),
                        )

    def _import_position(
        self, file: SourceFile, existing: ast.stmt | None
    ) -> tuple[int, int]:
        """The index in the body, and the offset, that the import goes to: next to an existing import of the module, or else
        before the first statement that is not a docstring or a `__future__` import.
        """
        body = file.tree.body
        if existing is not None:
            if not statement_fills_its_lines(file, existing):
                raise self.refuse(
                    MoveStaticMemberCodes.NEW_IMPORT_NEEDED,
                    f"There is no line next to the import of {self.target_module_name} in {file.path} to put the new import on.",
                )
            start, end = lines_of_statement(file, existing)
            imports_another_module_first = (
                isinstance(existing, ast.Import)
                and existing.names[0].name != self.target_module_name
            )
            if imports_another_module_first:
                return body.index(existing) + 1, end
            return body.index(existing), start
        index = 1 if body and is_docstring(body[0]) else 0
        while (
            index < len(body)
            and isinstance(body[index], ast.ImportFrom)
            and body[index].module == "__future__"
            and body[index].level == 0
        ):
            index += 1
        if index == len(body):
            return index, len(file.text)
        if not statement_fills_its_lines(file, body[index]):
            raise self.refuse(
                MoveStaticMemberCodes.NEW_IMPORT_NEEDED,
                f"There is no line in {file.path} to put the new import on.",
            )
        return index, lines_of_statement(file, body[index])[0]

    def _check_import_changes_are_unobservable(
        self, new_workspace: Workspace, imports: dict[str, _NewImport]
    ) -> None:
        for path, new_import in imports.items():
            if (
                "__getattr__"
                in self.context.bindings.module_of_file(self.target.path)
                .scope_of(self.target.tree)
                .bound_names
            ):
                raise self.refuse(
                    MoveStaticMemberCodes.NEW_IMPORT_NEEDED,
                    f"{self.target.path} defines __getattr__, which a from-import calls.",
                )
            if not new_import.may_be_first:
                continue
            reason = why_first_import_may_have_effects(
                new_workspace, self.target_module_name, new_workspace.file(path)
            )
            if reason is None:
                for occurrence in sys_modules_reads(self.context):
                    reason = f"{occurrence.file} reads sys.modules, which lists the modules that have run"
                    break
            if reason is None:
                for submodule_name in self.target_module_name.split(".")[1:]:
                    for file in self.workspace.files.values():
                        if any(
                            may_read_attribute(node, submodule_name)
                            for node in ast.walk(file.tree)
                        ):
                            reason = f"{file.path} may read .{submodule_name}, which the import sets"
            if reason is not None:
                message = f"{path} would import {self.target_module_name}, which may be its first import, and {reason}."
                if not self.allow_import_changes:
                    raise self.refuse(
                        MoveStaticMemberCodes.NEW_IMPORT_NEEDED,
                        message,
                        None,
                        f"To change the import anyway, which can change behavior, set the option "
                        f"{ALLOW_IMPORT_CHANGES_OPTION} (--allow-import-changes).",
                    )
                self.warnings.append(RefactoringWarning(IMPORT_CHANGE_WARNING, message))

    # --- edits

    def _edits(
        self,
        references: list[tuple[SourceFile, ast.Name]],
        imports: dict[str, _NewImport],
        target_class: ast.ClassDef | None,
    ) -> list[TextEdit]:
        workspace, source, target, member = (
            self.workspace,
            self.source,
            self.target,
            self.member,
        )
        newline = newline_of(source.text)
        indentation = _body_indentation(source, self.source_class)
        if indentation.strip(" \t") or not indentation:
            raise self.refuse(
                MoveStaticMemberCodes.TARGET_NOT_USABLE,
                "The body of the source class does not start on its own line.",
            )
        start, end = lines_of_statement(source, member)
        moved_text = source.text[start:end]
        inside = [
            receiver
            for file, receiver in references
            if file is source and start <= source.start_offset(receiver) < end
        ]
        for receiver in sorted(inside, key=source.start_offset, reverse=True):
            receiver_start, receiver_end = (
                source.start_offset(receiver) - start,
                source.end_offset(receiver) - start,
            )
            moved_text = (
                moved_text[:receiver_start]
                + self.target_class_name
                + moved_text[receiver_end:]
            )
        if not moved_text.endswith(("\n", "\r")):
            moved_text += newline
        edits = []
        text_before = source.text[:start]
        removed_start, removed_end = start, end
        if member is self.source_class.body[-1]:
            previous_text = text_before.rstrip()
            removed_start = len(previous_text) + len(
                re.match(r"[^\n]*\n?", text_before[len(previous_text) :]).group(0)
            )
        elif member is self.source_class.body[0] or re.search(
            r"(?:^|\n)[ \t]*\r?\n$", text_before
        ):
            removed_end += re.match(r"(?:[ \t]*\r?\n)*", source.text[end:]).end()
        edits.append(workspace.edit(source.path, removed_start, removed_end, ""))
        if target_class is None:
            edits.append(
                workspace.edit(
                    target.path,
                    0,
                    0,
                    f"class {self.target_class_name}:{newline}{moved_text}",
                )
            )
        else:
            if _body_indentation(target, target_class) != indentation:
                raise self.refuse(
                    MoveStaticMemberCodes.TARGET_NOT_USABLE,
                    "The two classes indent their bodies differently, or a body does not start on its own line.",
                )
            last_statement = target_class.body[-1]
            if not statement_fills_its_lines(target, last_statement):
                raise self.refuse(
                    MoveStaticMemberCodes.TARGET_NOT_USABLE,
                    "The last statement of the target does not fill its lines.",
                )
            separator = ""
            if isinstance(member, _FUNCTION_NODES):
                separator = newline_of(target.text)
            insert_at = lines_of_statement(target, last_statement)[1]
            if not target.text[:insert_at].endswith(("\n", "\r")):
                separator = newline_of(target.text) + separator
            edits.append(
                workspace.edit(
                    target.path, insert_at, insert_at, separator + moved_text
                )
            )
        for file, receiver in references:
            if receiver in inside:
                continue
            edits.append(
                workspace.edit(
                    file.path,
                    file.start_offset(receiver),
                    file.end_offset(receiver),
                    self.target_class_name,
                )
            )
        for path, new_import in imports.items():
            file = workspace.file(path)
            at = new_import.offset
            text = f"from {self.target_module_name} import {self.target_class_name}{newline_of(file.text)}"
            if at == len(file.text) and not file.text.endswith(("\n", "\r")):
                text = newline_of(file.text) + text
            edits.append(workspace.edit(path, at, at, text))
        edits.sort(key=lambda edit: (edit.file, edit.start.line, edit.start.column))
        return edits

    def _verify_new_trees(
        self,
        new_workspace: Workspace,
        references: list[tuple[SourceFile, ast.Name]],
        imports: dict[str, _NewImport],
        target_class: ast.ClassDef | None,
    ) -> None:
        """Each file is the old one with the member moved, each `Source` made the target, and the imports added."""
        copies: dict[str, tuple[ast.Module, dict[int, ast.AST]]] = {}

        def copy_of(file: SourceFile) -> tuple[ast.Module, dict[int, ast.AST]]:
            if file.path not in copies:
                tree = copy.deepcopy(file.tree)
                copies[file.path] = (
                    tree,
                    {id(a): b for a, b in zip(ast.walk(file.tree), ast.walk(tree))},
                )
            return copies[file.path]

        source_tree, source_map = copy_of(self.source)
        moved = source_map[id(self.member)]
        source_map[id(self.source_class)].body.remove(moved)
        if target_class is None:
            expected_new = syntax_trees.parse(
                f"class {self.target_class_name}:\n    pass\n"
            )
            expected_new.body[0].body = [moved]
            copies[self.target.path] = (expected_new, {})
        else:
            _, target_map = copy_of(self.target)
            target_map[id(target_class)].body.append(moved)
        for file, receiver in references:
            copy_of(file)[1][id(receiver)].id = self.target_class_name
        for path, new_import in imports.items():
            copy_of(self.workspace.file(path))[0].body.insert(
                new_import.index, new_import.statement
            )
        new_node_of: dict[int, ast.AST] = {}
        for path, (tree, _) in copies.items():
            new_tree = new_workspace.file(path).tree
            if syntax_trees.dump(tree) != syntax_trees.dump(new_tree):
                raise self.refuse(
                    RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                    f"{path} is not the expected program.",
                )
            new_node_of.update(
                {id(a): b for a, b in zip_strict(ast.walk(tree), ast.walk(new_tree))}
            )

        def new_node(file: SourceFile, node: ast.AST) -> ast.AST:
            return new_node_of[id(copies[file.path][1][id(node)])]

        self._verify_bindings(new_workspace, references, imports, new_node, new_node_of)

    def _verify_bindings(
        self,
        new_workspace: Workspace,
        references: list[tuple[SourceFile, ast.Name]],
        imports: dict[str, _NewImport],
        new_node: Callable[[SourceFile, ast.AST], ast.AST],
        new_node_of: dict[int, ast.AST],
    ) -> None:
        """Each name in the moved member binds as before, and each name that the edits wrote is the target class."""
        after = analyze_workspace(new_workspace)
        [target_class] = [
            statement
            for statement in new_workspace.file(self.target.path).tree.body
            if isinstance(statement, ast.ClassDef)
            and statement.name == self.target_class_name
        ]
        target_symbol = symbol_of_class(
            AnalyzedWorkspace(new_workspace, after),
            new_workspace.file(self.target.path),
            target_class,
        )
        if new_node(self.source, self.member) not in target_class.body:
            raise moved_code_changed("the member is not in the target class.")

        def check_is_target(path: str, node: ast.AST) -> None:
            occurrences = after.module_of_file(path).occurrences_of_node(node)
            if not occurrences or any(
                o.alternatives or after.origin_of(o.symbol) != target_symbol
                for o in occurrences
            ):
                raise moved_code_changed(
                    f"a name written in {path} is not the target class."
                )

        check = MovedCodeCheck(
            self.context.bindings,
            after,
            self.source.path,
            self.target.path,
            _is_same_symbol,
        )
        receivers = {id(receiver) for _, receiver in references}
        for node in ast.walk(self.member):
            if id(node) not in receivers:
                check.compare_names(node, new_node(self.source, node))
        in_member = {id(node) for node in ast.walk(self.member)}
        for file, receiver in references:
            check_is_target(
                self.target.path if id(receiver) in in_member else file.path,
                new_node(file, receiver),
            )
        for path, new_import in imports.items():
            check_is_target(path, new_node_of[id(new_import.statement.names[0])])


def _is_same_symbol(old: Symbol, new: Symbol) -> bool:
    """A variable inside the member moves with it; everything else is the same symbol."""
    if old.kind is SymbolKind.BINDING and old.scope:
        same_scopes = [key.kind for key in old.scope] == [key.kind for key in new.scope]
        return new.kind is SymbolKind.BINDING and old.name == new.name and same_scopes
    return old == new


def _request_from_options(location: Location, options: dict) -> MoveStaticMemberRequest:
    true_or_false_option(options, "widenAccessibility")
    return MoveStaticMemberRequest(
        location.file,
        location.start,
        required_name(options, "target"),
        location.selection_pattern,
        true_or_false_option(options, ALLOW_IMPORT_CHANGES_OPTION),
        true_or_false_option(options, CREATE_TARGET_OPTION),
        true_or_false_option(options, ALLOW_OPEN_CLASS_OPTION),
    )


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--target",
        required=True,
        help="the class to move the member to, such as pricing.Pricing",
    )
    command.add_argument(
        "--allow-import-changes",
        action="store_true",
        help="add imports even where that may run a module's code at another time; this can change behavior",
    )
    command.add_argument(
        "--create-target",
        action="store_true",
        help="create the target module next to the file if it does not exist",
    )
    command.add_argument(
        "--allow-open-class",
        action="store_true",
        help="move even if a library gets one of the classes or an object of it; this can change behavior",
    )


def _nodes_in_the_scope_of(class_node: ast.ClassDef) -> Iterator[ast.AST]:
    """The nodes of the class body, and of what it evaluates in its scope, such as decorators, defaults and
    the bounds of type parameters, but not the
    bodies of functions and classes in it, which have scopes of their own.
    """
    pending: list[ast.AST] = list(class_node.body)
    while pending:
        node = pending.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            pending.extend(node.args.defaults)
            pending.extend(
                default for default in node.args.kw_defaults if default is not None
            )
            if not isinstance(node, ast.Lambda):
                pending.extend(getattr(node, "type_params", ()))
                pending.extend(node.decorator_list)
                pending.extend(
                    argument.annotation
                    for argument in _arguments_of(node.args)
                    if argument.annotation
                )
                pending.extend([node.returns] if node.returns else [])
        elif isinstance(node, ast.ClassDef):
            pending.extend(getattr(node, "type_params", ()))
            pending.extend([*node.decorator_list, *node.bases, *node.keywords])
        else:
            pending.extend(ast.iter_child_nodes(node))


def _arguments_of(arguments: ast.arguments) -> list[ast.arg]:
    rest = [
        argument
        for argument in (arguments.vararg, arguments.kwarg)
        if argument is not None
    ]
    return [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, *rest]


DESCRIPTOR = RefactoringDescriptor(
    name="move-static-member",
    is_experimental=False,
    help="move a @staticmethod or literal class attribute to another closed class",
    location_kind=AtCursor(),
    request_class=MoveStaticMemberRequest,
    run=move_static_member,
    request_from_options=_request_from_options,
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: MoveStaticMemberRequest(
        location.file,
        location.start,
        arguments.target,
        location.selection_pattern,
        arguments.allow_import_changes,
        arguments.create_target,
        arguments.allow_open_class,
    ),
)
