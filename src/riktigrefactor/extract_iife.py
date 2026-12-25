"""Extract Non-capturing Lambda / IIFE, also called extract no-capture lambda (the specification's refactorings/extract-iife.md, Python section).

A selected expression becomes `(lambda a, b: <expr>)(a, b)`; selected whole statements become a nested
`def _extractedN(a, b): ...` immediately before `a, b = _extractedN(a, b)`.
The generated function captures nothing from enclosing function scopes: every local of an enclosing scope that the
selection uses is a parameter, and every local the selection writes and the rest of the function reads is returned and
assigned back. Module globals and builtins are looked up by name, so they are not passed. After the edit, the tool
checks with its own binding model and with CPython's `symtable` that the generated function has no free variables.

The tool refuses whenever it cannot prove that behavior is preserved; docs/extract-iife.md lists the reasons.
"""

from __future__ import annotations

import argparse
import ast
import bisect
import builtins
import re
import symtable
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import FrozenSet, Union

from riktigrefactor import newer_syntax
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    is_called_directly,
    use_of_frame_locals_reached_from,
    uses_of_callers_scope,
)
from riktigrefactor.extract_iife_allow_list import (
    unsupported_position_around,
    unsupported_syntax_in,
)
from riktigrefactor.frames_of_python import uses_of_cells
from riktigrefactor.module_import_effects import (
    imports_that_may_reach_by_another_module_name,
    names_of_submodules,
    workspace_makes_imports_lazy,
)
from riktigrefactor.moved_code import MovedCodeCheck, moved_code_changed
from riktigrefactor.names_in_strings import find_access_by_spelling
from riktigrefactor.names_set_from_outside import (
    why_name_may_not_be_the_builtin,
)
from riktigrefactor.protocol import (
    ALL_OCCURRENCES_OPTION,
    ExtractIifeRequest,
    Location,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    returning_refusals,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    required_name,
)
from riktigrefactor.rename import workspace_imports_main
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    LAZY_ANNOTATIONS_AVAILABLE,
    ModuleBindings,
    Occurrence,
    OccurrenceRole,
    Scope,
    ScopeKind,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    continues_the_line_before,
    is_fully_parenthesized,
    is_trivia,
    lines_with_endings,
    parent_map,
    statement_fills_its_lines,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.strict_zip import zip_strict
from riktigrefactor.truth_tests import truth_tests_would_change
from riktigrefactor.verification import OffsetShifter, symbols_after_edits, verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class Codes:
    """The refusal codes of Extract Non-capturing Lambda / IIFE (see refusal-codes.md)."""

    UNSUPPORTED_POSITION = "unsupported-position"
    NON_LOCAL_CONTROL_FLOW = "non-local-control-flow"
    UNREACHABLE_CODE_IN_SELECTION = "unreachable-code-in-selection"
    YIELD_IN_SELECTION = "yield-in-selection"
    AWAIT_IN_SELECTION = "await-in-selection"
    SUPER_OR_CLASS_CELL = "super-or-class-cell"
    DYNAMIC_SCOPE_ACCESS = "dynamic-scope-access"
    NONLOCAL_OR_GLOBAL_WRITE = "nonlocal-or-global-write"
    WALRUS_CROSSES_BOUNDARY = "walrus-crosses-boundary"
    DELETES_OUTER_VARIABLE = "deletes-outer-variable"
    EXPRESSION_IS_TARGET = "expression-is-assignment-target"
    POSSIBLY_UNBOUND_VARIABLE = "possibly-unbound-variable"
    WRITES_LOST_ON_EXCEPTION = "writes-lost-on-exception"
    CLOSURE_CAPTURES_VARIABLE = "closure-captures-variable"
    CLOSURE_OBSERVES_WRITTEN_VARIABLE = "closure-observes-written-variable"
    TRUTH_TEST_COUNT_CHANGES = "truth-test-count-changes"
    VARIABLE_WRITTEN_BY_CLOSURE = "variable-written-by-closure"
    DECLARATION_ESCAPES = "declaration-escapes"
    STATEMENTS_IN_CLASS_BODY = "statements-in-class-body"
    DOCSTRING_IN_SELECTION = "docstring-in-selection"
    MODULE_VARIABLE_VISIBLE_ELSEWHERE = "module-variable-visible-elsewhere"
    STAR_IMPORT_IN_SELECTION = "star-import-in-selection"
    DYNAMIC_CLASS_NAMESPACE = "dynamic-class-namespace"
    ENCLOSING_VARIABLE_COULD_CHANGE = "enclosing-variable-could-change"
    SYNTAX_NOT_SUPPORTED = "syntax-not-supported"
    PARAMETER_WOULD_CAPTURE = "parameter-would-capture"


_READ_ROLES = frozenset(
    {OccurrenceRole.READ, OccurrenceRole.AUGMENTED_WRITE, OccurrenceRole.DELETE}
)
_WRITE_ROLES = frozenset(
    {
        OccurrenceRole.WRITE,
        OccurrenceRole.AUGMENTED_WRITE,
        OccurrenceRole.DEFINITION,
        OccurrenceRole.IMPORT_BINDING,
        OccurrenceRole.EXCEPT_NAME,
        OccurrenceRole.MATCH_CAPTURE,
    }
)
_WRITE_OR_DELETE_ROLES = _WRITE_ROLES | {OccurrenceRole.DELETE}
_IMPLICIT_NAMES_OF_A_CLASS_BODY = frozenset(
    {
        "__annotate__",
        "__annotate_func__",
        "__annotations__",
        "__classcell__",
        "__classdict__",
        "__classdictcell__",
        "__conditional_annotations__",
        "__doc__",
        "__firstlineno__",
        "__module__",
        "__qualname__",
        "__static_attributes__",
        "__type_params__",
    }
)
_DYNAMIC_BUILTINS_IN_SELECTION = frozenset(
    {"eval", "exec", "locals", "vars", "globals", "dir"}
)
_DYNAMIC_BUILTINS_IN_FUNCTION = frozenset({"eval", "exec", "locals", "vars", "dir"})
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_COMPREHENSION_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_ARGUMENTS_THAT_BUILTINS_USE_UP: frozenset[tuple[str, int | str]] = frozenset(
    {
        *(
            (name, 0)
            for name in (
                "all",
                "any",
                "dict",
                "frozenset",
                "list",
                "max",
                "min",
                "next",
                "set",
                "sorted",
                "sum",
                "tuple",
            )
        ),
        *((name, "key") for name in ("max", "min", "sorted")),
    }
)
"""(builtin, parameter) pairs where the builtin runs the function or the generator that it gets there, and keeps no
reference to it: by position (the first positional argument) or by keyword. Any other argument may be stored, as
`dict(key=f)` and `max(a, b)` keep theirs."""
_BUILTINS_GIVING_BACK_ONE_OF_SEVERAL_ARGUMENTS = frozenset({"max", "min"})
_LOOP_NODES = (ast.For, ast.AsyncFor, ast.While)
_BUILTINS_THAT_SEE_LOCAL_VARIABLES = frozenset(
    {"locals", "vars", "dir", "eval", "exec", "breakpoint"}
)
_TRY_LIKE_NODES = tuple(
    getattr(ast, name)
    for name in ("Try", "TryStar", "With", "AsyncWith")
    if hasattr(ast, name)
)
_OPAQUE_STRING_NODES = tuple(
    getattr(ast, name)
    for name in ("JoinedStr", "TemplateStr", "FormattedValue", "Interpolation")
    if hasattr(ast, name)
)
_ROLES_THROUGH_A_MODULE = frozenset(
    {
        OccurrenceRole.ATTRIBUTE_READ,
        OccurrenceRole.ATTRIBUTE_WRITE,
        OccurrenceRole.ATTRIBUTE_DELETE,
        OccurrenceRole.IMPORT_SOURCE_NAME,
    }
)
_INDENT_UNIT = "    "


# --------------------------------------------------------------------------------------------------------------------
# Locating the selection
# --------------------------------------------------------------------------------------------------------------------


@dataclass
class Selection:
    file: SourceFile
    parents: dict[int, ast.AST]
    start: int
    """Start offset of the selected expression, or of the first selected statement (including its decorators)."""
    end: int
    """End offset of the selected expression, or of the last selected statement."""
    expression: ast.expr | None
    statements: list[ast.stmt]

    @property
    def anchor(self) -> ast.AST:
        return self.expression if self.expression is not None else self.statements[0]


def runs_at_once(scope: Scope) -> bool:
    """Whether the code of the scope runs where it is written, and never again.

    Code of every other kind of scope may run later: functions and lambdas, generator expressions, and also annotations,
    the values of type aliases, and the bounds and defaults of type parameters, which run when something asks for them.
    """
    if scope.kind is ScopeKind.COMPREHENSION:
        return isinstance(scope.node, (ast.ListComp, ast.SetComp, ast.DictComp))
    return scope.kind is ScopeKind.CLASS


def _binds_in_its_own_scope(binding: Occurrence) -> bool:
    """Whether the binding is in the scope of its variable, so that it makes the variable local there.

    An assignment after `nonlocal x` in a nested function or class only writes a variable that something else made local.
    A walrus in a comprehension binds in the scope around the comprehension.
    """
    scope = binding.scope
    while scope.kind is ScopeKind.COMPREHENSION and scope.parent is not None:
        scope = scope.parent
    return scope.path == binding.symbol.scope


def _refuse(
    code: str,
    message: str,
    file: SourceFile | None = None,
    start: int = 0,
    end: int = 0,
) -> RefusalError:
    location = file.location_of_offsets(start, end) if file is not None else None
    return RefusalError(code, message, location)


def _statement_blocks(tree: ast.AST) -> Iterable[list[ast.stmt]]:
    for node in ast.walk(tree):
        for _, value in ast.iter_fields(node):
            if (
                isinstance(value, list)
                and value
                and all(isinstance(item, ast.stmt) for item in value)
            ):
                yield value


def _is_docstring_statement(statement: ast.stmt, parents: dict[int, ast.AST]) -> bool:
    if not (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    ):
        return False
    parent = parents.get(id(statement))
    return (
        isinstance(parent, (ast.Module, ast.ClassDef, *_FUNCTION_NODES))
        and bool(parent.body)
        and parent.body[0] is statement
    )


def locate_selection(request: ExtractIifeRequest, workspace: Workspace) -> Selection:
    """Finds the one expression or the whole statements that the request selects, or refuses."""
    file = workspace.file(request.file)
    text = file.text
    raw_start = file.offset_of_position(request.start)
    raw_end = file.offset_of_position(request.end)
    if raw_start > raw_end:
        raise _refuse(
            RefusalCodes.INVALID_SELECTION, "The selection ends before it starts."
        )
    start, end = raw_start, raw_end
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        raise _refuse(RefusalCodes.INVALID_SELECTION, "The selection is empty.")
    parents = parent_map(file.tree)

    expression_by_span: dict[tuple[int, int], ast.expr] = {}
    for node in ast.walk(file.tree):
        if isinstance(node, ast.expr) and not isinstance(
            node, (ast.Slice, ast.Starred)
        ):
            expression_by_span.setdefault(
                (file.start_offset(node), file.end_offset(node)), node
            )
    expression = None
    expression_start, expression_end = start, end
    for _ in range(8):
        expression = expression_by_span.get((expression_start, expression_end))
        if expression is not None or not (
            text[expression_start] == "(" and text[expression_end - 1] == ")"
        ):
            break
        expression_start += 1
        expression_end -= 1
        while expression_start < expression_end and text[expression_start].isspace():
            expression_start += 1
        while expression_end > expression_start and text[expression_end - 1].isspace():
            expression_end -= 1
        if expression_start >= expression_end:
            break

    statements = None
    for candidate in _statement_blocks(file.tree):
        first_index = bisect.bisect_left(
            [statement_start(file, s) for s in candidate], raw_start
        )
        if first_index >= len(candidate):
            continue
        last_index = (
            bisect.bisect_right([file.end_offset(s) for s in candidate], raw_end) - 1
        )
        if last_index < first_index:
            continue
        if not is_trivia(
            text[raw_start : statement_start(file, candidate[first_index])]
        ):
            continue
        if not is_trivia(text[file.end_offset(candidate[last_index]) : raw_end]):
            continue
        statements = candidate[first_index : last_index + 1]
        break

    if statements is not None:
        only = statements[0]
        single_expression_statement = (
            len(statements) == 1
            and isinstance(only, ast.Expr)
            and expression is only.value
        )
        use_statements = not single_expression_statement or (
            statement_fills_its_lines(file, only)
            and not isinstance(parents.get(id(only)), ast.ClassDef)
        )
        if use_statements:
            return Selection(
                file,
                parents,
                statement_start(file, statements[0]),
                file.end_offset(statements[-1]),
                None,
                statements,
            )
    if expression is None:
        raise _refuse(
            RefusalCodes.INVALID_SELECTION,
            "The selection must be exactly one expression, or one or more whole statements of one block.",
            file,
            raw_start,
            raw_end,
        )
    return Selection(
        file,
        parents,
        file.start_offset(expression),
        file.end_offset(expression),
        expression,
        [],
    )


# --------------------------------------------------------------------------------------------------------------------
# Scopes around the selection
# --------------------------------------------------------------------------------------------------------------------


def _never_suppresses(
    context: AnalyzedWorkspace, module: ModuleBindings, statement: ast.AST
) -> bool:
    """Whether the statement is a `with` whose context managers are all files that the builtin `open` returns.

    The `__exit__` of a file closes it and returns None, so it lets every exception go on, and the body has run to its
    end when the statement completes. `open` must certainly be the builtin, which nothing replaces.
    """
    if not isinstance(statement, ast.With):
        return False
    for item in statement.items:
        manager = item.context_expr
        if not isinstance(manager, ast.Call) or not isinstance(manager.func, ast.Name):
            return False
        occurrences = module.occurrences_of_node(manager.func)
        if (
            len(occurrences) != 1
            or occurrences[0].alternatives
            or occurrences[0].symbol.kind is not SymbolKind.BUILTIN
            or occurrences[0].symbol.name != "open"
            or why_name_may_not_be_the_builtin(context, occurrences[0]) is not None
        ):
            return False
    return True


def _names_a_class_plainly(node: ast.expr) -> bool:
    """A name, a dotted name, or a tuple of them, as the type of an except clause usually is."""
    if isinstance(node, ast.Tuple):
        return all(_names_a_class_plainly(element) for element in node.elts)
    while isinstance(node, ast.Attribute):
        node = node.value
    return isinstance(node, ast.Name)


def scope_node_of(
    parents: dict[int, ast.AST],
    node: ast.AST,
    accepts_bodies_of_generic_definitions: bool = False,
) -> ast.AST:
    """The node whose scope `node` is evaluated in; refuses positions where a lambda or def cannot be introduced.

    The body of a generic function or class is inside the scope of its type parameters; elsewhere in such a definition
    (a bound, a default, an annotation) is always refused.
    """
    child = node
    while True:
        parent = parents.get(id(child))
        if parent is None:
            return child
        if isinstance(parent, newer_syntax.pattern) or (
            _OPAQUE_STRING_NODES and isinstance(parent, _OPAQUE_STRING_NODES)
        ):
            raise _refuse(
                Codes.UNSUPPORTED_POSITION,
                "The selection is inside a pattern or a formatted string, where it cannot be wrapped.",
            )
        if isinstance(parent, _FUNCTION_NODES):
            is_in_body = any(child is statement for statement in parent.body)
            if getattr(parent, "type_params", None) and not (
                accepts_bodies_of_generic_definitions and is_in_body
            ):
                raise _refuse(
                    Codes.UNSUPPORTED_POSITION,
                    "Functions with type parameters are not supported.",
                )
            if is_in_body:
                return parent
            if child is parent.returns:
                raise _refuse(
                    Codes.UNSUPPORTED_POSITION, "The selection is inside an annotation."
                )
        elif isinstance(parent, ast.Lambda):
            if child is parent.body:
                return parent
        elif isinstance(parent, ast.ClassDef):
            is_in_body = any(child is statement for statement in parent.body)
            if getattr(parent, "type_params", None) and not (
                accepts_bodies_of_generic_definitions and is_in_body
            ):
                raise _refuse(
                    Codes.UNSUPPORTED_POSITION,
                    "Classes with type parameters are not supported.",
                )
            if is_in_body:
                return parent
        elif isinstance(parent, ast.arg):
            raise _refuse(
                Codes.UNSUPPORTED_POSITION, "The selection is inside an annotation."
            )
        elif isinstance(parent, ast.comprehension):
            comprehension = parents[id(parent)]
            first_iterable = (
                child is parent.iter and comprehension.generators[0] is parent
            )  # type: ignore[attr-defined]
            if not first_iterable:
                return comprehension
        elif isinstance(parent, _COMPREHENSION_NODES):
            if not isinstance(child, ast.comprehension):
                return parent
        elif isinstance(parent, ast.AnnAssign) and child is parent.annotation:
            raise _refuse(
                Codes.UNSUPPORTED_POSITION, "The selection is inside an annotation."
            )
        elif hasattr(ast, "TypeAlias") and isinstance(parent, ast.TypeAlias):
            raise _refuse(
                Codes.UNSUPPORTED_POSITION, "The selection is inside a type alias."
            )
        child = parent


def owner_node_of_statement(parents: dict[int, ast.AST], statement: ast.AST) -> ast.AST:
    node = parents.get(id(statement))
    while node is not None and not isinstance(
        node, (ast.Module, ast.ClassDef, *_FUNCTION_NODES)
    ):
        node = parents.get(id(node))
    assert node is not None
    return node


# --------------------------------------------------------------------------------------------------------------------
# Definite assignment
# --------------------------------------------------------------------------------------------------------------------

State = Union[FrozenSet[Symbol], None]
"""The symbols that are definitely assigned; None means the point is unreachable (everything holds vacuously)."""


def _meet(*states: State) -> State:
    reachable = [state for state in states if state is not None]
    if not reachable:
        return None
    result = reachable[0]
    for state in reachable[1:]:
        result = result & state
    return result


def _child_blocks(statement: ast.stmt) -> list[list[ast.stmt]]:
    blocks = []
    for name in ("body", "orelse", "finalbody"):
        value = getattr(statement, name, None)
        if isinstance(value, list):
            blocks.append(value)
    for handler in getattr(statement, "handlers", []):
        blocks.append(handler.body)
    for case in getattr(statement, "cases", []):
        blocks.append(case.body)
    return blocks


def _is_try_star(statement: ast.AST) -> bool:
    """Whether it is a try statement with except* clauses, which are not exclusive: after one clause ran, or raised,
    each later clause still runs for its part of the group.
    """
    return hasattr(ast, "TryStar") and isinstance(statement, ast.TryStar)


def _has_break(statements: list[ast.stmt]) -> bool:
    for statement in statements:
        if isinstance(statement, ast.Break):
            return True
        if isinstance(statement, (*_FUNCTION_NODES, ast.ClassDef)):
            continue
        if isinstance(statement, _LOOP_NODES):
            if _has_break(statement.orelse):
                return True
            continue
        if any(_has_break(block) for block in _child_blocks(statement)):
            return True
    return False


class OccurrenceIndex:
    def __init__(self, occurrences: list[Occurrence]) -> None:
        self.occurrences = occurrences
        self.starts = [occurrence.start_offset for occurrence in occurrences]

    def within(self, start: int, end: int) -> list[Occurrence]:
        found = []
        index = bisect.bisect_left(self.starts, start)
        while index < len(self.occurrences) and self.starts[index] < end:
            if self.occurrences[index].end_offset <= end:
                found.append(self.occurrences[index])
            index += 1
        return found


class _Flow:
    """A conservative definite-assignment analysis of the variables of one scope (an under-approximation).

    It records the reads that may happen before an assignment, and snapshots the state before chosen statements.
    """

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        module: ModuleBindings,
        index: OccurrenceIndex,
        owner_path: tuple,
    ) -> None:
        self.context = context
        self.file = file
        self.module = module
        self.index = index
        self.owner_path = owner_path
        self.exposed: dict[Symbol, int] = {}
        self.snapshots: dict[int, State] = {}
        self.target_ids: set[int] = set()
        self.recording = True
        self.break_states: list[list[State]] = []
        """For each enclosing loop of the statement being analyzed, the states at its break statements."""

    def owned(self, occurrence: Occurrence) -> bool:
        symbol = occurrence.symbol
        return symbol.kind is SymbolKind.BINDING and symbol.scope == self.owner_path

    def _span(self, node: ast.AST) -> tuple[int, int]:
        if isinstance(node, ast.stmt):
            return statement_start(self.file, node), self.file.end_offset(node)
        return self.file.start_offset(node), self.file.end_offset(node)

    def reads(self, nodes: Iterable[ast.AST | None], state: State) -> None:
        if state is None or not self.recording:
            return
        for node in nodes:
            if node is None:
                continue
            start, end = self._span(node)
            for occurrence in self.index.within(start, end):
                if (
                    occurrence.role in _READ_ROLES
                    and self.owned(occurrence)
                    and occurrence.symbol not in state
                ):
                    self.exposed.setdefault(occurrence.symbol, occurrence.start_offset)

    def _roles_in(self, node: ast.AST, roles: Iterable[OccurrenceRole]) -> set[Symbol]:
        start, end = self._span(node)
        wanted = set(roles)
        return {
            o.symbol
            for o in self.index.within(start, end)
            if o.role in wanted and self.owned(o)
        }

    def target_symbols(self, target: ast.AST) -> set[Symbol]:
        symbols: set[Symbol] = set()
        if isinstance(target, ast.Name):
            for occurrence in self.module.occurrences_of_node(target):
                if occurrence.role in _WRITE_ROLES and self.owned(occurrence):
                    symbols.add(occurrence.symbol)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                symbols |= self.target_symbols(element)
        elif isinstance(target, ast.Starred):
            symbols |= self.target_symbols(target.value)
        return symbols

    def deleted_in(self, statements: list[ast.stmt]) -> set[Symbol]:
        """The end of an `except ... as name` clause deletes the name too."""
        deleted: set[Symbol] = set()
        for statement in statements:
            deleted |= self._roles_in(
                statement, [OccurrenceRole.DELETE, OccurrenceRole.EXCEPT_NAME]
            )
        return deleted

    def block(self, statements: list[ast.stmt], state: State) -> State:
        for statement in statements:
            if id(statement) in self.target_ids and id(statement) not in self.snapshots:
                self.snapshots[id(statement)] = state
            state = self.statement(statement, state)
        return state

    @staticmethod
    def _union(state: State, symbols: set[Symbol]) -> State:
        return None if state is None else state | symbols

    def statement(self, statement: ast.stmt, state: State) -> State:
        if isinstance(statement, ast.If):
            if_true, if_false = self.condition(statement.test, state)
            return _meet(
                self.block(statement.body, if_true),
                self.block(statement.orelse, if_false),
            )
        if isinstance(statement, ast.While):
            if_true, if_false = self.condition(
                statement.test, self._at_start_of_any_iteration(statement, state)
            )
            return self._loop(statement, if_false, if_true)
        if isinstance(statement, (ast.For, ast.AsyncFor)):
            state = self.expression(statement.iter, state)
            self.reads([statement.target], state)
            again = self._at_start_of_any_iteration(statement, state)
            return self._loop(
                statement,
                again,
                self._union(again, self.target_symbols(statement.target)),
            )
        if isinstance(statement, (ast.With, ast.AsyncWith)):
            targets: set[Symbol] = set()
            for item in statement.items:
                self.reads([item.context_expr, item.optional_vars], state)
                if item.optional_vars is not None:
                    targets |= self.target_symbols(item.optional_vars)
            inner = self._union(state, targets)
            body_end = self.block(statement.body, inner)
            if _never_suppresses(self.context, self.module, statement):
                return body_end
            after = self._union(
                state, self.targets_bound_before_anything_is_suppressed(statement)
            )
            return None if after is None else after - self.deleted_in(statement.body)
        if hasattr(statement, "handlers"):
            return self._try(statement, state)
        if isinstance(statement, newer_syntax.Match):
            return self._match(statement, state)
        return self._simple(statement, self._expressions_of(statement, state))

    def _expressions_of(self, statement: ast.stmt, state: State) -> State:
        """The state after the statement evaluated its expressions, before it binds its targets."""
        if isinstance(statement, ast.Assign):
            for node in [statement.value, *statement.targets]:
                state = self.expression(node, state)
            return state
        if isinstance(statement, (ast.AugAssign, ast.Expr, ast.Return, ast.Raise)):
            return self._in_order(ast.iter_child_nodes(statement), state)
        if isinstance(statement, ast.Assert):
            self.expression(statement.msg, self.condition(statement.test, state)[1])
            return state  # python -O leaves the statement out
        self.reads([statement], state)
        return state

    def _in_order(self, nodes: Iterable[ast.AST | None], state: State) -> State:
        for node in nodes:
            state = self.expression(node, state)
        return state

    def expression(self, node: ast.AST | None, state: State) -> State:
        """The state after the expression, which can assign variables with `:=`."""
        if node is None or state is None:
            return state
        if isinstance(node, ast.Name):
            self.reads([node], state)
            return state
        if isinstance(node, newer_syntax.NamedExpr):
            return self._union(
                self.expression(node.value, state), self.target_symbols(node.target)
            )
        if isinstance(node, ast.BoolOp):
            return _meet(*self.condition(node, state))
        if isinstance(node, ast.IfExp):
            if_true, if_false = self.condition(node.test, state)
            return _meet(
                self.expression(node.body, if_true),
                self.expression(node.orelse, if_false),
            )
        if isinstance(node, ast.Compare):
            after = self._in_order([node.left, node.comparators[0]], state)
            self._in_order(
                node.comparators[1:], after
            )  # the later operands may be skipped
            return after
        if isinstance(node, ast.Dict):
            return self._in_order(
                [item for pair in zip(node.keys, node.values) for item in pair], state
            )
        if isinstance(node, ast.Lambda):
            state = self._in_order([*node.args.defaults, *node.args.kw_defaults], state)
            self.reads([node.body], state)
            return state
        if isinstance(node, _COMPREHENSION_NODES):
            after = self.expression(node.generators[0].iter, state)
            inner = after
            for index, generator in enumerate(node.generators):
                if index > 0:
                    inner = self.expression(generator.iter, inner)
                self.reads([generator.target], inner)
                for test in generator.ifs:
                    inner = self.condition(test, inner)[0]
            self._in_order(
                [getattr(node, name, None) for name in ("key", "elt", "value")], inner
            )
            return after
        return self._in_order(ast.iter_child_nodes(node), state)

    def condition(self, node: ast.expr, state: State) -> tuple[State, State]:
        """The states after the expression was true, and after it was false."""
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            if_true, if_false = self.condition(node.operand, state)
            return if_false, if_true
        if isinstance(node, ast.BoolOp):
            decides_at = 1 if isinstance(node.op, ast.And) else 0
            decided: list[State] = []
            for operand in node.values:
                outcomes = self.condition(operand, state)
                decided.append(outcomes[decides_at])
                state = outcomes[1 - decides_at]
            return (
                (state, _meet(*decided))
                if decides_at == 1
                else (_meet(*decided), state)
            )
        after = self.expression(node, state)
        return after, after

    def targets_bound_before_anything_is_suppressed(
        self, statement: ast.With | ast.AsyncWith
    ) -> set[Symbol]:
        """The first context manager can suppress what later items, and unpacking into its own target, raise."""
        first_target = statement.items[0].optional_vars
        return (
            self.target_symbols(first_target)
            if isinstance(first_target, ast.Name)
            else set()
        )

    def _at_start_of_any_iteration(
        self, loop: ast.For | ast.AsyncFor | ast.While, state: State
    ) -> State:
        """What an earlier iteration deleted may still be unbound."""
        return None if state is None else state - self.deleted_in(loop.body)

    def _loop(self, statement, state_at_end: State, body_state: State) -> State:
        self.break_states.append([])
        self.block(statement.body, body_state)
        states_at_break = self.break_states.pop()
        deleted = self.deleted_in(statement.body)
        else_end = self.block(statement.orelse, state_at_end)
        if _has_break(statement.body):
            return _meet(
                else_end,
                *[
                    None if at_break is None else at_break - deleted
                    for at_break in states_at_break
                ],
            )
        return else_end

    def _try(self, statement, state: State) -> State:
        breaks_before = len(self.break_states[-1]) if self.break_states else 0
        body_end = self.block(statement.body, state)
        body_end = self.block(statement.orelse, body_end)
        handler_start = (
            None if state is None else state - self.deleted_in(statement.body)
        )
        ends = [body_end]
        handlers_are_exclusive = not _is_try_star(statement)
        for handler in statement.handlers:
            self.reads([handler.type], handler_start)
            name_symbols: set[Symbol] = set()
            if handler.name is not None:
                name_symbols = {
                    o.symbol
                    for o in self.index.within(
                        self.file.start_offset(handler),
                        self.file.start_offset(handler.body[0]),
                    )
                    if o.role is OccurrenceRole.EXCEPT_NAME and self.owned(o)
                }
            breaks_before_handler = (
                len(self.break_states[-1]) if self.break_states else 0
            )
            end = self.block(handler.body, self._union(handler_start, name_symbols))
            ends.append(None if end is None else end - name_symbols)
            if not handlers_are_exclusive and handler_start is not None:
                handler_start = (
                    handler_start - self.deleted_in(handler.body) - name_symbols
                )
            if self.break_states:
                at_breaks = self.break_states[-1]
                at_breaks[breaks_before_handler:] = [
                    None if at_break is None else at_break - name_symbols
                    for at_break in at_breaks[breaks_before_handler:]
                ]
        after_try = _meet(*ends)
        if statement.finalbody and self.break_states:
            deleted_by_finally = self.deleted_in(statement.finalbody)
            recorded = self.break_states[-1]
            for index in range(breaks_before, len(recorded)):
                if recorded[index] is not None:
                    recorded[index] = recorded[index] - deleted_by_finally
        if statement.finalbody:
            unsafe = self.deleted_in(
                statement.body + statement.orelse + statement.handlers
            )  # a handler also unbinds the name it binds with `as`
            self.block(statement.finalbody, None if state is None else state - unsafe)
            recording, self.recording = self.recording, False
            try:
                return self.block(statement.finalbody, after_try)
            finally:
                self.recording = recording
        return after_try

    def _match(self, statement, state: State) -> State:
        state = self.expression(statement.subject, state)
        ends: list[State] = []
        exhaustive = False
        for case in statement.cases:
            self.reads([case.pattern], state)
            captures = {
                o.symbol
                for o in self.index.within(*self._span(case.pattern))
                if o.role is OccurrenceRole.MATCH_CAPTURE and self.owned(o)
            }
            matched = self._union(state, captures)
            if case.guard is not None:
                matched = self.condition(case.guard, matched)[0]
            ends.append(self.block(case.body, matched))
            if (
                isinstance(case.pattern, newer_syntax.MatchAs)
                and case.pattern.pattern is None
                and case.guard is None
            ):
                exhaustive = True
        if not exhaustive:
            ends.append(state)
        return _meet(*ends)

    def _simple(self, statement: ast.stmt, state: State) -> State:
        if isinstance(statement, ast.Break):
            if state is not None and self.break_states:
                self.break_states[-1].append(state)
            return None
        if isinstance(statement, (ast.Return, ast.Raise, ast.Continue)):
            return None
        if state is None:
            return None
        if isinstance(statement, ast.Assign):
            written: set[Symbol] = set()
            for target in statement.targets:
                written |= self.target_symbols(target)
            return state | written
        if isinstance(statement, ast.AugAssign):
            return state | self.target_symbols(statement.target)
        if isinstance(statement, ast.AnnAssign):
            if statement.value is not None:
                return state | self.target_symbols(statement.target)
            return state
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            return state | self._roles_in(statement, [OccurrenceRole.IMPORT_BINDING])
        if isinstance(statement, (*_FUNCTION_NODES, ast.ClassDef)):
            defined = {
                o.symbol
                for o in self.module.occurrences_of_node(statement)
                if o.role is OccurrenceRole.DEFINITION and self.owned(o)
            }
            if isinstance(statement, ast.ClassDef):
                # The class body runs here, and can unbind a variable of this scope after `nonlocal`.
                state = state - self.deleted_in(statement.body)
            return state | defined
        if isinstance(statement, ast.Delete):
            return state - self._roles_in(statement, [OccurrenceRole.DELETE])
        return state


# --------------------------------------------------------------------------------------------------------------------
# The refactoring
# --------------------------------------------------------------------------------------------------------------------


@dataclass
class Plan:
    parameters: list[Symbol] = field(default_factory=list)
    returned: list[Symbol] = field(default_factory=list)


class Extraction:
    ACCEPTS_BODIES_OF_GENERIC_DEFINITIONS = False
    """Whether the selection may be in the body of a generic function or class, when it uses none of its type parameters."""
    ACCEPTS_RETURN_AT_THE_END_OF_THE_FUNCTION = True

    def __init__(self, request: ExtractIifeRequest, workspace: Workspace) -> None:
        self.workspace = workspace
        self.selection = locate_selection(request, workspace)
        self.file = self.selection.file
        self.text = self.file.text
        self.parents = self.selection.parents
        self.start = self.selection.start
        self.end = self.selection.end
        self.region_end = self.end
        self.is_statements = self.selection.expression is None
        self.returns_from_the_function = False
        """Whether the selection has a `return` of the function around it, and so ends that function on every path."""
        self.bindings: WorkspaceBindings = analyze_workspace(workspace)
        self.context = AnalyzedWorkspace(workspace, self.bindings)
        self.module: ModuleBindings = self.bindings.modules[self.file.module_key]
        self.index = OccurrenceIndex(self.module.occurrences)
        self.scope_by_path: dict[tuple, Scope] = {
            scope.path: scope for scope in self.module.scopes
        }
        self.state_cache: dict[int, State] = {}
        self.exposed_cache: dict[tuple, dict[Symbol, int]] = {}

    # ---- helpers ----

    def refuse(self, code: str, message: str) -> RefusalError:
        return _refuse(code, message, self.file, self.start, self.end)

    def inside(self, offset: int) -> bool:
        return self.start <= offset < self.end

    def spelling(self, symbol: Symbol) -> str:
        for occurrence in self.index.within(self.start, self.end):
            if occurrence.symbol == symbol:
                return occurrence.source_name
        return symbol.name

    @staticmethod
    def is_closure_between(occurrence_scope: Scope, owner: Scope) -> bool:
        """Whether code in `occurrence_scope` may run later than the code of `owner` around it."""
        scope: Scope | None = occurrence_scope
        while scope is not None and scope is not owner:
            if not runs_at_once(scope):
                return True
            scope = scope.parent
        return False

    def is_closure_inside_selection(self, occurrence_scope: Scope) -> bool:
        return self.is_closure_between(occurrence_scope, self.scope)

    def runs_later(self, occurrence: Occurrence, owner: Scope) -> bool:
        """Whether a function or a generator expression makes the occurrence run later than the code of `owner` around it."""
        return self.is_closure_between(occurrence.scope, owner) or any(
            not self.is_used_up_at_once(generator)
            for generator in self.generators_that_assign(occurrence)
        )

    def generators_that_assign(
        self, occurrence: Occurrence
    ) -> Iterable[ast.GeneratorExp]:
        """`:=` assigns a variable of the function around the comprehension, but when the generator expression runs."""
        if occurrence.role not in _WRITE_ROLES or occurrence.file != self.file.path:
            return
        node = self.parents.get(id(occurrence.node))
        while node is not None and node is not occurrence.scope.node:
            if isinstance(node, ast.GeneratorExp):
                yield node
            node = self.parents.get(id(node))

    # ---- the whole refactoring ----

    def extract(self) -> Result:
        accepts_generic = self.ACCEPTS_BODIES_OF_GENERIC_DEFINITIONS
        scope_node = scope_node_of(self.parents, self.selection.anchor, accepts_generic)
        if self.is_statements:
            for statement in self.selection.statements:
                scope_node_of(self.parents, statement, accepts_generic)
        position = unsupported_position_around(self.parents, self.selection.anchor)
        if position is not None:
            raise self.refuse(
                Codes.SYNTAX_NOT_SUPPORTED,
                f"The selection is in {position}, which is not known to be safe.",
            )
        scope = self.module.scope_of(scope_node)
        supported = (
            ScopeKind.MODULE,
            ScopeKind.FUNCTION,
            ScopeKind.LAMBDA,
            ScopeKind.CLASS,
            ScopeKind.COMPREHENSION,
        )
        if scope is None or scope.kind not in supported:
            raise self.refuse(
                RefusalCodes.UNSUPPORTED_SCOPING,
                "The scope of the selection is not supported.",
            )
        self.scope = scope
        self.scope_node = scope_node
        enclosing: Scope | None = scope
        while enclosing is not None:
            if accepts_generic and enclosing.kind is ScopeKind.TYPE_PARAMETERS:
                self.check_no_type_parameter_is_used(enclosing)
            elif enclosing.kind in (
                ScopeKind.TYPE_PARAMETERS,
                ScopeKind.ANNOTATION,
                ScopeKind.TYPE_ALIAS_VALUE,
            ):
                raise self.refuse(
                    RefusalCodes.UNSUPPORTED_SCOPING,
                    "Type parameter and annotation scopes are not supported.",
                )
            enclosing = enclosing.parent
        self.check_kind_of_scope()
        self.check_docstring()
        self.check_not_a_target()
        self.check_callee_with_keywords()
        self.check_tuple_is_a_value()
        self.check_truth_is_tested_as_often()
        self.scan_structure()
        self.check_nothing_sees_the_locals_of_its_caller()
        self.collect_ancestors()
        self.collect_variables_to_keep()
        self.classify_occurrences()
        return self.rewrite(self.plan())

    def rewrite(self, plan: Plan) -> Result:
        new_text, generated_offset, kind, name = self.generate(plan)
        return self.finish(new_text, generated_offset, kind, name, plan)

    # ---- structural preconditions ----

    def check_no_type_parameter_is_used(self, type_parameters: Scope) -> None:
        """A function outside the generic definition cannot see its type parameters."""
        for occurrence in self.index.within(self.start, self.end):
            for symbol in (occurrence.symbol, *occurrence.alternatives):
                if symbol.scope == type_parameters.path:
                    raise self.refuse(
                        RefusalCodes.UNSUPPORTED_SCOPING,
                        f"The selection uses the type parameter {occurrence.source_name}, which the new function "
                        "could not see.",
                    )

    def check_kind_of_scope(self) -> None:
        if self.is_statements and self.scope.kind is ScopeKind.CLASS:
            raise self.refuse(
                Codes.STATEMENTS_IN_CLASS_BODY,
                "A function defined in a class body would become a method; select an expression instead.",
            )
        if self.scope.kind is ScopeKind.CLASS:
            self.check_class_namespace()

    def check_docstring(self) -> None:
        if self.is_statements:
            statements = self.selection.statements
        else:
            parent = self.parents.get(id(self.selection.expression))
            statements = [parent] if isinstance(parent, ast.Expr) else []
        for statement in statements:
            if _is_docstring_statement(statement, self.parents):
                raise self.refuse(
                    Codes.DOCSTRING_IN_SELECTION,
                    "The selection includes a docstring, which would stop being one.",
                )

    def check_callee_with_keywords(self) -> None:
        parent = self.parents.get(id(self.selection.expression))
        if (
            isinstance(parent, ast.Call)
            and parent.func is self.selection.expression
            and parent.keywords
        ):
            raise self.refuse(
                Codes.UNSUPPORTED_POSITION,
                "The selection is the callee of a call with keyword arguments, which could no longer be matched to its parameters.",
            )

    def check_tuple_is_a_value(self) -> None:
        """The items between the brackets of a subscript are a tuple that only a subscript can hold."""
        expression = self.selection.expression
        if not isinstance(expression, ast.Tuple) or is_fully_parenthesized(
            self.text[self.start : self.end]
        ):
            return
        only_starred = len(expression.elts) == 1 and isinstance(
            expression.elts[0], ast.Starred
        )
        if only_starred or any(
            isinstance(element, ast.Slice) for element in expression.elts
        ):
            raise self.refuse(
                Codes.UNSUPPORTED_POSITION,
                "The selection is the slices of a subscript, not a value.",
            )

    def check_truth_is_tested_as_often(self) -> None:
        """`if a and b:` tests `a` once; `if f(a, b):` tests it in `f`, and again the `a` that `f` returns."""
        if self.is_statements:
            return
        expression = self.selection.expression
        if truth_tests_would_change(
            expression, expression, lambda node: self.parents.get(id(node))
        ):
            raise self.refuse(
                Codes.TRUTH_TEST_COUNT_CHANGES,
                "The selection is a condition that Python tests by jumping, such as `a and b` or `a < b < c` in an "
                "`if`; returned from a function, the operand that decides it would be tested for truth twice. "
                "Select the whole statement, or an operand.",
            )

    def check_not_a_target(self) -> None:
        context = getattr(self.selection.expression, "ctx", None)
        if isinstance(context, (ast.Store, ast.Del)):
            raise self.refuse(
                Codes.EXPRESSION_IS_TARGET,
                "The expression is assigned to or deleted, so it is not a value.",
            )

    def scan_structure(self) -> None:
        roots = (
            self.selection.statements
            if self.is_statements
            else [self.selection.expression]
        )
        for root in roots:
            self._scan(root, nested=False, loop_depth=0)
            unsupported = unsupported_syntax_in(root)
            if unsupported is not None:
                raise self.refuse(
                    Codes.SYNTAX_NOT_SUPPORTED,
                    f"The selection contains {type(unsupported).__name__}, which is not known to mean the same in a function.",
                )
        selected = self.index.within(self.start, self.end)
        for occurrence in selected:
            symbol = occurrence.symbol
            if (
                symbol.kind is SymbolKind.BUILTIN
                and symbol.name == "super"
                and self.is_in_class_around_selection(occurrence)
            ):
                raise self.refuse(
                    Codes.SUPER_OR_CLASS_CELL,
                    "super makes its function capture the class that holds it.",
                )
            if (
                symbol.kind is SymbolKind.BUILTIN
                and symbol.name in _DYNAMIC_BUILTINS_IN_SELECTION
            ):
                raise self.refuse(
                    Codes.DYNAMIC_SCOPE_ACCESS,
                    f"The selection uses {symbol.name}, which observes or changes scopes by name.",
                )
        if not self.is_statements:
            return
        if self.scope.kind is ScopeKind.MODULE:
            if self.module.dynamic_name_uses:
                raise self.refuse(
                    Codes.DYNAMIC_SCOPE_ACCESS,
                    "The module uses names by spelling (star import, __all__, eval, globals, ...).",
                )
            return
        function_start = self.file.start_offset(self.scope_node)
        function_end = self.file.end_offset(self.scope_node)
        for occurrence in self.index.within(function_start, function_end):
            symbol = occurrence.symbol
            if (
                symbol.kind is SymbolKind.BUILTIN
                and symbol.name in _DYNAMIC_BUILTINS_IN_FUNCTION
            ):
                raise self.refuse(
                    Codes.DYNAMIC_SCOPE_ACCESS,
                    f"The enclosing function uses {symbol.name}, which could observe the new local function.",
                )

    def is_in_class_around_selection(self, occurrence: Occurrence) -> bool:
        for scope in (occurrence.scope, *occurrence.scope.enclosing_scopes()):
            if scope.kind is ScopeKind.CLASS:
                return not self.inside(self.file.start_offset(scope.node))
        return False

    def check_nothing_sees_the_locals_of_its_caller(self) -> None:
        """`locals` and its relatives see the function that calls them, under whatever name they are called."""
        context = self.context
        region = (self.start, self.end)
        if self.is_statements:
            region = (
                (
                    self.file.start_offset(self.scope_node),
                    self.file.end_offset(self.scope_node),
                )
                if self.scope.path
                else region
            )
        if (
            use_of_frame_locals_reached_from(context, self.file, self.start, self.end)
            is not None
        ):
            raise self.refuse(
                Codes.DYNAMIC_SCOPE_ACCESS,
                "The selection can call code that reads f_locals, which could see the variables of the new function instead.",
            )
        for name, occurrence in uses_of_callers_scope(context):
            is_called_here = (
                occurrence.file == self.file.path
                and region[0] <= occurrence.start_offset < region[1]
            )
            if is_called_here or not is_called_directly(context, occurrence):
                raise self.refuse(
                    Codes.DYNAMIC_SCOPE_ACCESS,
                    f"{name} is used in {occurrence.file}, and could see the variables of the new function instead.",
                )

    def _scan(self, node: ast.AST, nested: bool, loop_depth: int) -> None:
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            raise self.refuse(
                Codes.NONLOCAL_OR_GLOBAL_WRITE,
                "The selection contains a global or nonlocal declaration.",
            )
        if hasattr(ast, "TypeAlias") and isinstance(node, ast.TypeAlias):
            raise self.refuse(
                RefusalCodes.UNSUPPORTED_SCOPING, "The selection contains a type alias."
            )
        if getattr(node, "type_params", None):
            raise self.refuse(
                RefusalCodes.UNSUPPORTED_SCOPING,
                "The selection contains a definition with type parameters.",
            )
        if getattr(node, "is_lazy", 0):
            raise self.refuse(
                Codes.DECLARATION_ESCAPES,
                "A lazy import must stay in the module, outside any function.",
            )
        if isinstance(node, ast.ImportFrom) and any(
            alias.name == "*" for alias in node.names
        ):
            raise self.refuse(
                Codes.STAR_IMPORT_IN_SELECTION, "The selection contains a star import."
            )
        if (
            isinstance(node, ast.ImportFrom)
            and node.module == "__future__"
            and node.level == 0
        ):
            raise self.refuse(
                Codes.DECLARATION_ESCAPES,
                "A __future__ import must stay at the top of the module.",
            )
        if (
            isinstance(node, ast.AnnAssign)
            and not nested
            and self.scope.kind in (ScopeKind.MODULE, ScopeKind.CLASS)
        ):
            raise self.refuse(
                Codes.DECLARATION_ESCAPES,
                "An annotated assignment at module or class level records its annotation in __annotations__, "
                "which a function would not.",
            )
        if isinstance(node, ast.Name) and node.id == "__class__":
            raise self.refuse(
                Codes.SUPER_OR_CLASS_CELL, "The selection uses __class__."
            )
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "super"
        ):
            if not node.args and not node.keywords:
                raise self.refuse(
                    Codes.SUPER_OR_CLASS_CELL,
                    "The selection uses zero-argument super(), which depends on its function.",
                )
        if not nested:
            if isinstance(node, ast.Return):
                self.check_selection_ends_the_function()
                self.returns_from_the_function = True
            if isinstance(node, (ast.Break, ast.Continue)) and loop_depth == 0:
                raise self.refuse(
                    Codes.NON_LOCAL_CONTROL_FLOW,
                    "The selection contains break or continue that leaves it.",
                )
            if isinstance(node, (ast.Yield, ast.YieldFrom)):
                self.check_yield()
            if (
                isinstance(node, ast.Raise)
                and node.exc is None
                and self.is_in_except_star_clause()
            ):
                raise self.refuse(
                    Codes.UNSUPPORTED_POSITION,
                    "The selection re-raises what an except* clause around it caught, which only the clause itself can do "
                    "without adding a traceback entry; with one, Python puts the exception in another group.",
                )
            is_async_comprehension = (
                isinstance(node, ast.comprehension) and node.is_async
            )
            if (
                isinstance(node, (ast.Await, ast.AsyncFor, ast.AsyncWith))
                or is_async_comprehension
            ):
                raise self.refuse(
                    Codes.AWAIT_IN_SELECTION,
                    "The selection contains await or an async construct.",
                )
        if isinstance(node, (*_FUNCTION_NODES, ast.Lambda)):
            arguments = node.args
            header = [] if isinstance(node, ast.Lambda) else [*node.decorator_list]
            header += [
                *arguments.defaults,
                *[default for default in arguments.kw_defaults if default is not None],
            ]
            for child in header:
                self._scan(child, nested, loop_depth)
            for child in node.body if isinstance(node.body, list) else [node.body]:
                self._scan(child, True, 0)
            return
        if isinstance(node, ast.ClassDef):
            for child in [
                *node.decorator_list,
                *node.bases,
                *[keyword.value for keyword in node.keywords],
            ]:
                self._scan(child, nested, loop_depth)
            for child in node.body:
                self._scan(child, True, 0)
            return
        if isinstance(node, _LOOP_NODES):
            for child in ast.iter_child_nodes(node):
                in_else = any(child is statement for statement in node.orelse)
                self._scan(child, nested, loop_depth if in_else else loop_depth + 1)
            return
        for child in ast.iter_child_nodes(node):
            self._scan(child, nested, loop_depth)

    def is_in_except_star_clause(self) -> bool:
        node = self.parents.get(id(self.selection.anchor))
        while node is not None and not isinstance(
            node, (*_FUNCTION_NODES, ast.Lambda, ast.ClassDef)
        ):
            parent = self.parents.get(id(node))
            if (
                isinstance(node, ast.ExceptHandler)
                and type(parent).__name__ == "TryStar"
            ):
                return True
            node = parent
        return False

    def check_selection_ends_the_function(self) -> None:
        """After the end of the function's body nothing runs, so `return f(...)` there does what the selection's `return` did.

        Falling off the end of the new function returns None, as falling off the end of this one does.
        """
        if (
            self.ACCEPTS_RETURN_AT_THE_END_OF_THE_FUNCTION
            and isinstance(self.scope_node, _FUNCTION_NODES)
            and self.selection.statements[-1] is self.scope_node.body[-1]
        ):
            return
        raise self.refuse(
            Codes.NON_LOCAL_CONTROL_FLOW,
            "The selection contains return, and code of the function may run after the selection.",
        )

    def is_in_an_async_generator(self) -> bool:
        return isinstance(self.scope_node, ast.AsyncFunctionDef) and any(
            isinstance(node, ast.Yield)
            for statement in self.scope_node.body
            for node in _nodes_that_run_in_the_same_function(statement)
        )

    def check_yield(self) -> None:
        raise self.refuse(Codes.YIELD_IN_SELECTION, "The selection contains yield.")

    # ---- the context of the selection ----

    def collect_ancestors(self) -> None:
        self.ancestor_statements: list[ast.stmt] = []
        self.loop_spans: list[tuple[int, int]] = []
        self.try_like_ancestor = False
        self.guard_captures: set[Symbol] = set()
        self.walrus_bound_before: set[Symbol] = set()
        if self.is_statements:
            self.ancestor_statements.append(self.selection.statements[0])
        else:
            self.collect_walrus_bound_before()
        child: ast.AST = self.selection.anchor
        node: ast.AST | None = self.parents.get(id(child))
        within_scope = True
        while node is not None:
            if node is self.scope_node:
                within_scope = False
            if isinstance(node, ast.stmt):
                self.ancestor_statements.append(node)
            if within_scope and isinstance(node, _LOOP_NODES):
                self.loop_spans.append(
                    (statement_start(self.file, node), self.file.end_offset(node))
                )
            if (
                within_scope
                and isinstance(node, _TRY_LIKE_NODES)
                and self.observes_lost_writes(node, child)
                and not self.handlers_end_the_function_unobserved(node, child)
                and not _never_suppresses(self.context, self.module, node)
            ):
                self.try_like_ancestor = True
            if isinstance(node, newer_syntax.match_case) and child is node.guard:
                span = (
                    self.file.start_offset(node.pattern),
                    self.file.end_offset(node.pattern),
                )
                self.guard_captures |= {
                    o.symbol
                    for o in self.index.within(*span)
                    if o.role is OccurrenceRole.MATCH_CAPTURE
                }
            child = node
            node = self.parents.get(id(node))

    @staticmethod
    def observes_lost_writes(node: ast.AST, child: ast.AST) -> bool:
        """Whether code of this try or with, other than the child that holds the selection, runs after an exception."""
        if not isinstance(
            node, (ast.Try, *([ast.TryStar] if hasattr(ast, "TryStar") else []))
        ):
            return True  # a context manager can swallow the exception
        if any(child is statement for statement in node.body):
            return True  # an except clause or the finally clause runs
        if any(child is statement for statement in node.finalbody):
            return False
        if _is_try_star(node) and any(
            child is handler for handler in node.handlers[:-1]
        ):
            return True  # each later except* clause runs too, when its part of the group is left
        return bool(
            node.finalbody
        )  # in a handler or the else clause, only the finally clause runs

    def handlers_end_the_function_unobserved(
        self, node: ast.AST, child: ast.AST
    ) -> bool:
        """Whether the try has no finally clause and each except clause at once returns or raises, reading no variable
        that the selection assigns or deletes.

        An exception that leaves the selection then either leaves the try, where the try statements and with statements
        around it are judged on their own, or ends in a return or raise that cannot see what the selection did not
        assign: neither the else clause nor the code after the try runs. A handler that calls code that reads frames, or
        calls `locals`, `vars`, `dir`, `eval`, `exec`, or `breakpoint`, could see them.
        """
        if (
            not isinstance(node, ast.Try)
            or node.finalbody
            or not node.handlers
            or not any(child is statement for statement in node.body)
        ):
            return False
        changed = {
            o.symbol
            for o in self.index.within(self.start, self.end)
            if o.role in _WRITE_OR_DELETE_ROLES
        }
        for handler in node.handlers:
            if handler.type is not None and not _names_a_class_plainly(handler.type):
                return False
            if len(handler.body) != 1 or not isinstance(
                handler.body[0], (ast.Return, ast.Raise)
            ):
                return False
            span = (self.file.start_offset(handler), self.file.end_offset(handler))
            for occurrence in self.index.within(*span):
                symbols = (occurrence.symbol, *occurrence.alternatives)
                if any(symbol in changed for symbol in symbols) or any(
                    symbol.kind is SymbolKind.BUILTIN
                    and symbol.name in _BUILTINS_THAT_SEE_LOCAL_VARIABLES
                    for symbol in symbols
                ):
                    return False
            if use_of_frame_locals_reached_from(self.context, self.file, *span):
                return False
        return True

    def collect_walrus_bound_before(self) -> None:
        """Variables that an operand evaluated before the selection, in the same statement, always assigns with :=."""
        child: ast.AST = self.selection.anchor
        node = self.parents.get(id(child))
        while node is not None and not isinstance(node, ast.stmt):
            for earlier in self.operands_evaluated_before(node, child):
                value = (
                    earlier.value
                    if isinstance(earlier, (ast.keyword, ast.Starred))
                    else earlier
                )
                if isinstance(value, newer_syntax.NamedExpr):
                    for occurrence in self.module.occurrences_of_node(value.target):
                        if occurrence.role in _WRITE_ROLES:
                            self.walrus_bound_before.add(occurrence.symbol)
            child = node
            node = self.parents.get(id(node))

    def operands_evaluated_before(self, node: ast.AST, child: ast.AST) -> list[ast.AST]:
        operands: list[ast.AST]
        if isinstance(node, ast.Call):
            operands = [node.func, *node.args, *node.keywords]
        elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            operands = list(node.elts)
        elif isinstance(node, ast.BinOp):
            operands = [node.left, node.right]
        elif isinstance(node, ast.Subscript):
            operands = [node.value, node.slice]
        elif isinstance(node, ast.Dict):
            operands = [item for item in [*node.keys, *node.values] if item is not None]
        else:
            return []
        operands.sort(key=self.file.start_offset)
        for index, operand in enumerate(operands):
            if operand is child:
                return operands[:index]
        return []

    def in_enclosing_loop(self, offset: int) -> bool:
        return any(start <= offset < end for start, end in self.loop_spans)

    # ---- variables crossing the boundary ----

    def is_repeated_in(self, owner: Scope) -> bool:
        """Whether one run of the owner's code can run the selection more than once."""
        child: ast.AST = self.selection.anchor
        node = self.parents.get(id(child))
        while node is not None and child is not owner.node:
            if isinstance(node, _LOOP_NODES):
                if child is not getattr(node, "iter", None) and not any(
                    child is statement for statement in node.orelse
                ):
                    return True
            elif (
                isinstance(node, _COMPREHENSION_NODES)
                and child is not node.generators[0]
            ) or (isinstance(node, ast.comprehension) and child is not node.iter):
                return True
            child = node
            node = self.parents.get(id(node))
        return False

    def is_shared_by_iterations(self, symbol: Symbol) -> bool:
        """Whether the selection assigns a variable that it uses again when a loop around it repeats it."""
        owner = self.scope_by_path.get(symbol.scope)
        return (
            owner is not None
            and symbol.module == self.file.module_key
            and self.is_repeated_in(owner)
            and any(
                o.symbol == symbol and o.role in _WRITE_ROLES
                for o in self.index.within(self.start, self.end)
            )
        )

    def is_carried_by_a_loop(self, symbol: Symbol) -> bool:
        """Whether the selection may read what it assigned to the variable in an earlier iteration of a loop around it."""
        return self.is_shared_by_iterations(
            symbol
        ) and symbol in self.read_before_assigned(symbol.scope)

    def read_before_assigned(self, owner_path: tuple) -> dict[Symbol, int]:
        """The variables of the scope that the selection may read before it assigns them."""
        if owner_path not in self.exposed_cache:
            flow = _Flow(self.context, self.file, self.module, self.index, owner_path)
            if self.is_statements:
                flow.block(self.selection.statements, frozenset())
            else:
                flow.expression(self.selection.expression, frozenset())
            self.exposed_cache[owner_path] = flow.exposed
        return self.exposed_cache[owner_path]

    def check_closures_share_the_variables_of_all_iterations(self) -> None:
        """A function made in a loop sees what later iterations assign; as a local function's variable, each run has its own."""
        for occurrence in self.index.within(self.start, self.end):
            symbol = occurrence.symbol
            if (
                occurrence.role not in _READ_ROLES
                and occurrence.role not in _WRITE_ROLES
            ):
                continue
            if (
                symbol.kind is not SymbolKind.BINDING
                or not symbol.scope
                or len(symbol.scope) > len(self.scope.path)
            ):
                continue
            outlives = self.may_outlive_the_iteration(
                occurrence.scope
            ) or self.runs_later(occurrence, occurrence.scope)
            if not outlives or not self.is_shared_by_iterations(symbol):
                continue
            raise self.refuse(
                Codes.CLOSURE_CAPTURES_VARIABLE,
                f"A function created in the selection uses {occurrence.source_name}, which the selection assigns again in the "
                "next iteration of the loop around it; a local function would have a new variable each time.",
            )

    def may_outlive_the_iteration(self, occurrence_scope: Scope) -> bool:
        """Whether the code is in a function that the selection creates, other than one that a builtin uses up at once."""
        scope: Scope | None = occurrence_scope
        while scope is not None and scope not in (
            self.scope,
            *self.scope.enclosing_scopes(),
        ):
            if not runs_at_once(scope) and not self.is_used_up_at_once(scope.node):
                return True
            scope = scope.parent
        return False

    def is_used_up_at_once(self, node: ast.AST) -> bool:
        """An argument of a builtin that is proven to run it and keep no reference to it."""
        parent = self.parents.get(id(node))
        parameter: int | str
        if isinstance(parent, ast.keyword):
            if parent.arg is None:
                return False
            parameter = parent.arg
            parent = self.parents.get(id(parent))
        else:
            if (
                not isinstance(node, ast.GeneratorExp)
                or not isinstance(parent, ast.Call)
                or node not in parent.args
            ):
                return False
            if any(isinstance(argument, ast.Starred) for argument in parent.args):
                return False
            parameter = parent.args.index(node)
        if (
            not isinstance(parent, ast.Call)
            or node is parent.func
            or not isinstance(parent.func, ast.Name)
        ):
            return False
        builtins = [
            o.symbol.name
            for o in self.module.occurrences_of_node(parent.func)
            if o.symbol.kind is SymbolKind.BUILTIN
        ]
        if (
            len(builtins) != 1
            or (builtins[0], parameter) not in _ARGUMENTS_THAT_BUILTINS_USE_UP
        ):
            return False
        return (
            parameter != 0
            or builtins[0] not in _BUILTINS_GIVING_BACK_ONE_OF_SEVERAL_ARGUMENTS
            or len(parent.args) == 1
        )

    def crossing(self, symbol: Symbol) -> bool:
        return any(
            not self.inside(o.start_offset)
            for o in self.bindings.occurrences_of(symbol)
        )

    def collect_variables_to_keep(self) -> None:
        """Variables of the function that the selection assigns, which are returned although nothing reads them later.

        In the original the variable keeps its value until it is assigned again or the function ends, so the caller assigns
        it too. Where it cannot be returned, because it may not be assigned or is a definition, only when its value is freed
        changes, which Python does not promise (garbage collection timing).
        """
        self.kept: set[Symbol] = set()
        if self.scope.kind is ScopeKind.MODULE or not self.is_statements:
            return  # every variable is returned, or a lambda cannot assign
        if self.returns_from_the_function:
            return  # the variables end with the function, as before
        candidates: list[Symbol] = []
        for occurrence in self.index.within(self.start, self.end):
            symbol = occurrence.symbol
            if (
                occurrence.role not in _WRITE_ROLES
                or symbol.scope != self.scope.path
                or symbol in candidates
            ):
                continue
            if not self.is_deleted_at_the_end(symbol):
                candidates.append(symbol)
        end_state = _Flow(
            self.context, self.file, self.module, self.index, self.scope.path
        ).block(self.selection.statements, frozenset())
        for symbol in candidates:
            if self.may_be_read_after(symbol):
                self.kept.add(symbol)
                continue
            is_definition = any(
                o.symbol == symbol and o.role is OccurrenceRole.DEFINITION
                for o in self.index.within(self.start, self.end)
            )
            is_bound = (
                end_state is None or symbol in end_state or self.bound_before(symbol)
            )
            is_unbound_inside = any(
                o.symbol == symbol
                and o.role in (OccurrenceRole.DELETE, OccurrenceRole.EXCEPT_NAME)
                for o in self.index.within(self.start, self.end)
            )
            if not is_definition and is_bound and not is_unbound_inside:
                self.kept.add(symbol)

    def is_kept_only(self, symbol: Symbol) -> bool:
        """Returned only so that its value is freed when it was, as nothing outside the selection uses the variable."""
        return (
            symbol in self.kept
            and not self.crossing(symbol)
            and not self.is_carried_by_a_loop(symbol)
        )

    def is_deleted_at_the_end(self, symbol: Symbol) -> bool:
        deletions = [
            s for s in self.selection.statements or [] if isinstance(s, ast.Delete)
        ]
        last = max(
            (
                self.file.start_offset(s)
                for s in deletions
                if symbol in self.symbols_in(s)
            ),
            default=-1,
        )
        return last >= 0 and all(
            o.start_offset >= last or self.inside(o.start_offset)
            for o in self.bindings.occurrences_of(symbol)
        )

    def symbols_in(self, node: ast.AST) -> set[Symbol]:
        return {
            o.symbol
            for o in self.index.within(
                self.file.start_offset(node), self.file.end_offset(node)
            )
        }

    def classify_occurrences(self) -> None:
        scope_path = self.scope.path
        is_module = self.scope.kind is ScopeKind.MODULE
        self.first_seen: dict[Symbol, int] = {}
        self.reads: dict[Symbol, int] = {}
        self.writes: dict[Symbol, int] = {}
        for occurrence in self.index.within(self.start, self.end):
            if (
                occurrence.role not in _READ_ROLES
                and occurrence.role not in _WRITE_ROLES
            ):
                continue
            symbol = occurrence.symbol
            if (
                symbol.kind is not SymbolKind.BINDING
                or symbol.module != self.file.module_key
            ):
                continue
            owner_path = symbol.scope
            if (
                len(owner_path) > len(scope_path)
                or scope_path[: len(owner_path)] != owner_path
            ):
                continue  # owned by a scope inside the selection
            if not owner_path and not is_module:
                if occurrence.role in _WRITE_OR_DELETE_ROLES:
                    raise self.refuse(
                        Codes.NONLOCAL_OR_GLOBAL_WRITE,
                        f"The selection assigns {occurrence.source_name}, a module global here.",
                    )
                continue
            module_global = is_module and not owner_path
            if module_global:
                if occurrence.role is OccurrenceRole.DELETE:
                    raise self.refuse(
                        Codes.DELETES_OUTER_VARIABLE,
                        f"The selection deletes {occurrence.source_name}, a module attribute.",
                    )
                if self.is_ephemeral_module_name(symbol):
                    continue
            is_attribute = module_global or self.scope.kind is ScopeKind.CLASS
            is_used_again = (
                self.crossing(symbol)
                or self.is_carried_by_a_loop(symbol)
                or symbol in self.kept
            )
            if not is_used_again and not (
                (is_attribute or owner_path != scope_path)
                and occurrence.role in _WRITE_ROLES
            ):
                continue
            owner = self.scope_by_path.get(owner_path)
            if owner is None or not self._owner_supported(owner):
                raise self.refuse(
                    RefusalCodes.UNSUPPORTED_SCOPING,
                    f"The scope that owns {occurrence.source_name} is not supported.",
                )
            if occurrence.role is OccurrenceRole.DELETE:
                raise self.refuse(
                    Codes.DELETES_OUTER_VARIABLE,
                    f"The selection deletes {occurrence.source_name}.",
                )
            if occurrence.role in _WRITE_ROLES:
                if owner_path != scope_path:
                    raise self.refuse(
                        Codes.NONLOCAL_OR_GLOBAL_WRITE,
                        f"The selection assigns {occurrence.source_name}, a variable of an enclosing function.",
                    )
                if not self.is_statements:
                    raise self.refuse(
                        Codes.WALRUS_CROSSES_BOUNDARY,
                        f"The expression assigns {occurrence.source_name}, which a lambda cannot do.",
                    )
                self.writes.setdefault(symbol, occurrence.start_offset)
            if occurrence.role in _READ_ROLES:
                self.reads.setdefault(symbol, occurrence.start_offset)
            self.first_seen.setdefault(symbol, occurrence.start_offset)
        if is_module:
            self.reads = {
                s: offset
                for s, offset in self.reads.items()
                if s.scope or s in self.writes
            }

    def is_ephemeral_module_name(self, symbol: Symbol) -> bool:
        """A name that only an except clause of the selection binds and that nothing else uses: it is gone afterwards."""
        occurrences = self.bindings.occurrences_of(symbol)
        return all(self.inside(o.start_offset) for o in occurrences) and all(
            o.role is OccurrenceRole.EXCEPT_NAME
            for o in occurrences
            if o.role in _WRITE_ROLES
        )

    def _owner_supported(self, owner: Scope) -> bool:
        if owner.kind in (
            ScopeKind.FUNCTION,
            ScopeKind.LAMBDA,
            ScopeKind.COMPREHENSION,
        ):
            return True
        return owner.kind in (ScopeKind.CLASS, ScopeKind.MODULE) and owner is self.scope

    # ---- definite assignment before the selection ----

    def state_before(self, owner: Scope) -> State:
        key = id(owner)
        if key in self.state_cache:
            return self.state_cache[key]
        node = owner.node
        initial = frozenset(
            o.symbol
            for o in self.module.occurrences
            if o.role is OccurrenceRole.PARAMETER
            and o.symbol.scope == owner.path
            and o.symbol.kind is SymbolKind.BINDING
        )
        anchor_statement = None
        for statement in self.ancestor_statements:
            if owner_node_of_statement(self.parents, statement) is node:
                anchor_statement = statement
                break
        body = (
            node.body
            if isinstance(node, (ast.Module, ast.ClassDef, *_FUNCTION_NODES))
            else []
        )
        result: State = initial
        if anchor_statement is not None:
            flow = _Flow(self.context, self.file, self.module, self.index, owner.path)
            flow.target_ids = {id(anchor_statement)}
            flow.block(body, initial)
            result = flow.snapshots.get(id(anchor_statement), frozenset())
            if result is not None:
                result -= flow.deleted_in(
                    self._statements_that_may_run_before_the_selection(anchor_statement)
                )
        self.state_cache[key] = result
        return result

    def _statements_that_may_run_before_the_selection(
        self, statement: ast.stmt
    ) -> list[ast.stmt]:
        """Those inside the statement: a loop's condition runs again after its body, and a handler's type after the try's."""
        if isinstance(statement, ast.While) and self.inside_node(statement.test):
            return statement.body
        if any(
            h.type is not None and self.inside_node(h.type)
            for h in getattr(statement, "handlers", [])
        ):
            return statement.body
        return []

    def inside_node(self, node: ast.AST) -> bool:
        return self.file.start_offset(
            node
        ) <= self.start and self.end <= self.file.end_offset(node)

    def bound_before(self, symbol: Symbol) -> bool:
        if symbol in self.guard_captures or symbol in self.walrus_bound_before:
            return True
        owner = self.scope_by_path[symbol.scope]
        if owner.kind is ScopeKind.COMPREHENSION:
            return self._comprehension_variable_bound(symbol, owner)
        if owner is not self.scope:
            if any(
                o.role is OccurrenceRole.DELETE
                for o in self.bindings.occurrences_of(symbol)
            ):
                return False
        state = self.state_before(owner)
        return state is None or symbol in state

    def _comprehension_variable_bound(self, symbol: Symbol, owner: Scope) -> bool:
        node = owner.node
        elements = (
            [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
        )  # type: ignore[attr-defined]
        for element in elements:
            if self.file.start_offset(
                element
            ) <= self.start and self.end <= self.file.end_offset(element):
                return True
        target_ends = []
        for occurrence in self.bindings.occurrences_of(symbol):
            if occurrence.role not in _WRITE_ROLES:
                continue
            for generator in node.generators:  # type: ignore[attr-defined]
                if (
                    self.file.start_offset(generator.target)
                    <= occurrence.start_offset
                    < self.file.end_offset(generator.target)
                ):
                    target_ends.append(self.file.end_offset(generator.target))
                    break
            else:
                return False
        return all(end <= self.start for end in target_ends)

    # ---- the plan ----

    def live_after(self, symbol: Symbol) -> bool:
        return symbol in self.kept or self.may_be_read_after(symbol)

    def may_be_read_after(self, symbol: Symbol) -> bool:
        if self.is_carried_by_a_loop(symbol):
            return True
        owner = self.scope_by_path[symbol.scope]
        for occurrence in self.bindings.occurrences_of(symbol):
            if (
                self.inside(occurrence.start_offset)
                or occurrence.role not in _READ_ROLES
            ):
                continue
            if occurrence.start_offset >= self.end or self.in_enclosing_loop(
                occurrence.start_offset
            ):
                return True
            if self.is_closure_between(occurrence.scope, owner):
                return True
        return False

    def is_stable(self, symbol: Symbol) -> bool:
        """The variable is assigned at most once, before the selection, and not inside a loop that holds both."""
        owner = self.scope_by_path[symbol.scope]
        occurrences = self.bindings.occurrences_of(symbol)
        writes = [o for o in occurrences if o.role in _WRITE_ROLES]
        if len(writes) > 1:
            return False
        if any(o.role is OccurrenceRole.DELETE for o in occurrences):
            return False
        if any(o.role is OccurrenceRole.EXCEPT_NAME for o in writes):
            return False  # the end of the except clause unbinds the name
        if not writes:
            return True
        write = writes[0]
        if write.start_offset >= self.start or self.runs_later(write, owner):
            return False
        for node in ast.walk(self.file.tree):
            if isinstance(node, (*_LOOP_NODES, *_COMPREHENSION_NODES)):
                if isinstance(node, ast.stmt):
                    start, end = (
                        statement_start(self.file, node),
                        self.file.end_offset(node),
                    )
                else:
                    start, end = (
                        self.file.start_offset(node),
                        self.file.end_offset(node),
                    )
                if start <= write.start_offset < end and start <= self.start < end:
                    return False
        return True

    def plan(self) -> Plan:
        module_level = self.is_statements and self.scope.kind is ScopeKind.MODULE
        if module_level:
            self.check_module_variables(set(self.writes))
        tracked = set(self.reads) | set(self.writes)
        for symbol in tracked:
            owner = self.scope_by_path[symbol.scope]
            for occurrence in self.bindings.occurrences_of(symbol):
                if occurrence.role in _WRITE_OR_DELETE_ROLES and self.runs_later(
                    occurrence, owner
                ):
                    raise self.refuse(
                        Codes.VARIABLE_WRITTEN_BY_CLOSURE,
                        f"{self.spelling(symbol)} is assigned by a nested function or a generator expression, so a copy could "
                        "have another value.",
                    )
        for occurrence in self.index.within(self.start, self.end):
            symbol = occurrence.symbol
            if (
                occurrence.role in _READ_ROLES
                and symbol in tracked
                and not self.is_kept_only(symbol)
            ):
                if self.is_closure_inside_selection(
                    occurrence.scope
                ) and not self.is_stable(symbol):
                    raise self.refuse(
                        Codes.CLOSURE_CAPTURES_VARIABLE,
                        f"A function created in the selection uses {occurrence.source_name}, which changes, so a copy could go stale.",
                    )
        self.check_closures_share_the_variables_of_all_iterations()
        plan = Plan()
        exposed: set[Symbol] = set()
        must_assign: frozenset[Symbol] = frozenset()
        if self.is_statements:
            flow = _Flow(
                self.context, self.file, self.module, self.index, self.scope.path
            )
            end_state = flow.block(self.selection.statements, frozenset())
            exposed = set(flow.exposed)
            must_assign = frozenset(self.writes) if end_state is None else end_state
            self.check_bare_annotations()
            self.check_reads_are_reachable(exposed)
            for symbol in self.writes:
                if self.returns_from_the_function:
                    self.check_no_closure_observes(symbol)
                elif module_level or self.live_after(symbol):
                    self.check_returnable(symbol)
                    plan.returned.append(symbol)
            if plan.returned and self.try_like_ancestor and self.writes_can_be_lost():
                plan.returned = [
                    symbol for symbol in plan.returned if self.may_be_read_after(symbol)
                ]  # the rest: when it is freed
            if plan.returned and self.try_like_ancestor and self.writes_can_be_lost():
                raise self.refuse(
                    Codes.WRITES_LOST_ON_EXCEPTION,
                    "An exception raised in the selection after it assigned a variable would lose that assignment, "
                    "which a try or with block could observe.",
                )
            if not module_level:
                self.check_variables_stay_local(set(plan.returned))
        needed: set[Symbol] = set()
        for symbol in self.reads:
            if (
                symbol.scope != self.scope.path
                or not self.is_statements
                or symbol in exposed
            ):
                needed.add(symbol)
        for symbol in plan.returned:
            if symbol not in must_assign:
                self.check_not_unbound_by_except_clause(symbol)
                needed.add(symbol)
        for symbol in sorted(needed, key=lambda s: self.first_seen.get(s, 0)):
            if not self.bound_before(
                symbol
            ) and not self.free_variable_read_is_equivalent(symbol):
                raise self.refuse(
                    Codes.POSSIBLY_UNBOUND_VARIABLE,
                    f"{self.spelling(symbol)} might not be assigned when the selection runs, and passing it would fail earlier.",
                )
            plan.parameters.append(symbol)
        self.check_parameters_capture_nothing(plan.parameters)
        self.check_enclosing_variables_cannot_change(plan.parameters)
        self.check_no_code_reaches_the_cells_of([*plan.parameters, *plan.returned])
        if module_level:
            plan.returned.sort(key=lambda s: self.writes[s])
        else:
            plan.returned.sort(key=lambda s: self.first_seen.get(s, 0))
        return plan

    def check_reads_are_reachable(self, exposed: set[Symbol]) -> None:
        """A variable that only code after a `return` or `raise` reads is not passed, so that code would mean another one."""
        for symbol, offset in self.reads.items():
            if (
                symbol.scope == self.scope.path
                and symbol not in exposed
                and symbol not in self.writes
            ):
                location = self.file.location_of_offsets(
                    offset, offset + len(self.spelling(symbol))
                )
                raise RefusalError(
                    Codes.UNREACHABLE_CODE_IN_SELECTION,
                    f"Only code that never runs reads {self.spelling(symbol)} here.",
                    location,
                    "Remove the unreachable code first.",
                )

    def check_bare_annotations(self) -> None:
        """`x: int` makes `x` a local variable of the function, which it must stay when nothing else does that."""
        for occurrence in self.index.within(self.start, self.end):
            symbol = occurrence.symbol
            if (
                occurrence.role is not OccurrenceRole.ANNOTATION_ONLY
                or symbol in self.writes
                or not self.crossing(symbol)
            ):
                continue
            if all(
                self.inside(binding.start_offset)
                for binding in self.bindings.binding_occurrences_of(symbol)
                if _binds_in_its_own_scope(binding)
            ):
                raise self.refuse(
                    Codes.DECLARATION_ESCAPES,
                    f"Only the annotation in the selection makes {occurrence.source_name} a local variable of the function.",
                )

    def check_variables_stay_local(self, returned: set[Symbol]) -> None:
        """A variable that the rest of the function uses is local because something binds it in the function.

        When every binding is in the selection and the call does not assign the variable, the function would read the
        global or the builtin instead, where it read the unbound local before.
        """
        for occurrence in self.index.within(self.start, self.end):
            symbol = occurrence.symbol
            if (
                symbol.kind is not SymbolKind.BINDING
                or symbol.scope != self.scope.path
                or symbol in returned
                or not self.crossing(symbol)
            ):
                continue
            if all(
                self.inside(binding.start_offset)
                for binding in self.bindings.binding_occurrences_of(symbol)
            ):
                raise self.refuse(
                    Codes.DECLARATION_ESCAPES,
                    f"Only the selection makes {occurrence.source_name} a local variable of the function, and the "
                    "call would not assign it, so the rest of the function would read another variable.",
                )

    def check_not_unbound_by_except_clause(self, symbol: Symbol) -> None:
        for occurrence in self.index.within(self.start, self.end):
            if (
                occurrence.symbol == symbol
                and occurrence.role is OccurrenceRole.EXCEPT_NAME
            ):
                raise self.refuse(
                    Codes.POSSIBLY_UNBOUND_VARIABLE,
                    f"The end of an except clause unbinds {occurrence.source_name}, and returning it would fail earlier.",
                )

    def check_parameters_capture_nothing(self, parameters: list[Symbol]) -> None:
        """A function in a class body skips the class's variables: with one as a parameter, it would find that."""
        parameter_of_name = {symbol.name: symbol for symbol in parameters}
        for occurrence in self.index.within(self.start, self.end):
            symbol = occurrence.symbol
            captor = parameter_of_name.get(symbol.name)
            if captor is None or captor == symbol or occurrence.role not in _READ_ROLES:
                continue
            if len(symbol.scope) <= len(self.scope.path):
                raise self.refuse(
                    Codes.PARAMETER_WOULD_CAPTURE,
                    f"{occurrence.source_name} means two variables in the selection, and both would be the parameter.",
                )

    # ---- what the selection can do while it runs ----

    def check_enclosing_variables_cannot_change(self, parameters: list[Symbol]) -> None:
        """A variable that an enclosing function can assign while the selection runs must be copied as it is read.

        The owner of a variable can assign it while a function (or generator expression) nested in it runs: it is a
        suspended generator or coroutine that the selection resumes, or it runs in another thread. The call copies the
        variable, so the copy reads the same value only when nothing that runs code or reads what another thread can
        change comes before the original read.
        """
        changing = [
            symbol
            for symbol in self.reads
            if self.is_closure_between(self.scope, self.scope_by_path[symbol.scope])
            and not self.is_stable(symbol)
        ]
        if not changing or self.copies_read_the_values_the_selection_reads(
            changing, parameters
        ):
            return
        symbol = changing[0]
        raise self.refuse(
            Codes.ENCLOSING_VARIABLE_COULD_CHANGE,
            f"{self.spelling(symbol)} belongs to an enclosing function, which could assign it while the "
            "selection runs; passing it would keep the old value.",
        )

    def check_no_code_reaches_the_cells_of(self, copied: list[Symbol]) -> None:
        """A variable that a nested function uses is in a cell, which the functions using it share and code can write.

        The generated function has a cell of its own for its copy, so a write to one cell would miss the other.
        """
        in_a_cell = [
            symbol
            for symbol in copied
            if any(
                self.is_closure_between(
                    occurrence.scope, self.scope_by_path[symbol.scope]
                )
                for occurrence in self.bindings.occurrences_of(symbol)
            )
        ]
        if not in_a_cell:
            return
        for file, node, attribute in uses_of_cells(self.workspace.files.values()):
            raise RefusalError(
                Codes.DYNAMIC_SCOPE_ACCESS,
                f"{self.spelling(in_a_cell[0])} is in the cell of a closure, and {attribute} in {file.path} may write "
                "it, which the copy in the new function would not see.",
                file.location_of_node(node),
            )

    def copies_read_the_values_the_selection_reads(
        self, changing: list[Symbol], parameters: list[Symbol]
    ) -> bool:
        """Whether every read of a changing variable comes first, before anything that another thread could observe.

        The arguments are read when the generated function is called, in the order of the parameters. Moving a read
        of a changing variable earlier is unobservable only past reads of what no other code can assign: constants,
        variables that only this function assigns, and variables assigned once before the selection. A global or a
        builtin can be assigned by another thread between the two reads, so the copy must not move past one, and two
        changing variables must be copied in the order they are read.
        """
        names = self.names_loaded_before_code_runs()
        offsets_loaded_first = {self.file.start_offset(name) for name in names}
        for occurrence in self.index.within(self.start, self.end):
            if occurrence.symbol in changing and occurrence.role in _READ_ROLES:
                if occurrence.start_offset not in offsets_loaded_first:
                    return False
        symbols = [self.symbol_loaded_by(name) for name in names]
        last_changing_read = max(
            (index for index, symbol in enumerate(symbols) if symbol in changing),
            default=-1,
        )
        copied_in_order: list[Symbol] = []
        for symbol in symbols[: last_changing_read + 1]:
            if symbol in changing:
                if copied_in_order and copied_in_order[-1] == symbol:
                    continue
                if symbol in copied_in_order:
                    return False
                copied_in_order.append(symbol)
            elif symbol is None or not self.only_this_function_can_change(symbol):
                return False
        return copied_in_order == [
            symbol for symbol in parameters if symbol in changing
        ]

    def symbol_loaded_by(self, name: ast.Name) -> Symbol | None:
        occurrences = self.module.occurrences_of_node(name)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            return None
        return occurrences[0].symbol

    def only_this_function_can_change(self, symbol: Symbol) -> bool:
        """A variable of a function that the selection's own code assigns, or that is assigned once before it."""
        if (
            symbol.kind is not SymbolKind.BINDING
            or symbol.module != self.file.module_key
            or not symbol.scope
        ):
            return False
        owner = self.scope_by_path.get(symbol.scope)
        if owner is None:
            return False
        return not self.is_closure_between(self.scope, owner) or self.is_stable(symbol)

    def names_loaded_before_code_runs(self) -> list[ast.Name]:
        """The names that the selection loads, in evaluation order, before its first step that could run code.

        Loading a name or a constant, and building a tuple, list, or slice, run no code. Every other step can (an
        operator, attribute access, a call, a truth test, formatting, unpacking, or an assignment, which can free the
        old value), so nothing after it counts. Statements count only up to the first one's first such step.
        """
        names: list[ast.Name] = []

        def evaluate_in_order(nodes: Iterable[ast.AST | None]) -> bool:
            return all(node is None or evaluate(node) for node in nodes)

        def evaluate(node: ast.AST) -> bool:
            """Records the names `node` loads before it runs code; True when it finishes without running any."""
            if isinstance(node, ast.Constant):
                return True
            if isinstance(node, ast.Name):
                names.append(node)
                return True
            if isinstance(node, (ast.Tuple, ast.List)):
                return evaluate_in_order(node.elts)
            if isinstance(node, ast.Slice):
                return evaluate_in_order([node.lower, node.upper, node.step])
            if isinstance(node, ast.Call):
                keyword_values = [
                    keyword.value
                    for keyword in node.keywords
                    if keyword.arg is not None
                ]
                if len(keyword_values) == len(node.keywords):
                    evaluate_in_order([node.func, *node.args, *keyword_values])
                return False
            operands_before_the_step: list[ast.AST] = []
            if isinstance(node, ast.Starred) or isinstance(node, ast.Attribute):
                operands_before_the_step = [node.value]
            elif isinstance(node, ast.Subscript):
                operands_before_the_step = [node.value, node.slice]
            elif isinstance(node, ast.BinOp):
                operands_before_the_step = [node.left, node.right]
            elif isinstance(node, ast.UnaryOp):
                operands_before_the_step = [node.operand]
            elif isinstance(node, ast.Compare):
                operands_before_the_step = [node.left, node.comparators[0]]
            elif isinstance(node, ast.BoolOp):
                operands_before_the_step = [node.values[0]]
            elif isinstance(node, ast.IfExp):
                operands_before_the_step = [node.test]
            elif isinstance(node, ast.JoinedStr):
                return evaluate_in_order(node.values)
            elif isinstance(node, ast.FormattedValue):
                operands_before_the_step = [node.value]
            evaluate_in_order(operands_before_the_step)
            return False

        if not self.is_statements:
            evaluate(self.selection.expression)
            return names
        first = self.selection.statements[0]
        if isinstance(first, ast.Expr) or (
            isinstance(first, (ast.Assign, ast.AnnAssign)) and first.value is not None
        ):
            evaluate(first.value)
        elif isinstance(first, ast.AugAssign) and isinstance(first.target, ast.Name):
            names.append(first.target)
            evaluate(first.value)
        return names

    @staticmethod
    def _is_flat_name_target(target: ast.AST, allow_starred: bool) -> bool:
        if isinstance(target, ast.Name):
            return True
        if isinstance(target, (ast.Tuple, ast.List)):
            return all(
                isinstance(element, ast.Name)
                or (
                    allow_starred
                    and isinstance(element, ast.Starred)
                    and isinstance(element.value, ast.Name)
                )
                for element in target.elts
            )
        return False

    def writes_can_be_lost(self) -> bool:
        """Whether an exception could leave the selection after it assigned a variable that is returned.

        Not when the first statement that assigns such a variable does so as its last step, and every statement after it
        only copies names and constants, so it cannot raise. Python evaluates the value, unpacks it, and only then stores
        into plain names, and a single-name import binds the name after it has imported. A chained assignment stores its
        targets from left to right, so only its first target may unpack. A name that a later statement reads is not one
        that the selection assigns or deletes, so it is bound before the selection and stays bound.
        """
        statements = self.selection.statements
        return not self.is_assigned_only_as_the_last_step(
            {
                s
                for s in self.writes
                if self.live_after(s) or self.scope.kind is ScopeKind.MODULE
            }
        )

    def is_assigned_only_as_the_last_step(self, symbols: set[Symbol]) -> bool:
        statements = self.selection.statements
        for index, statement in enumerate(statements):
            start, end = (
                statement_start(self.file, statement),
                self.file.end_offset(statement),
            )
            if any(
                o.symbol in symbols and o.role in _WRITE_ROLES
                for o in self.index.within(start, end)
            ):
                changed_in_selection = frozenset(
                    o.symbol
                    for o in self.index.within(self.start, self.end)
                    if o.role in _WRITE_OR_DELETE_ROLES
                )
                return self._assignment_is_last_step(statement) and all(
                    self.only_copies_plain_values(later, changed_in_selection)
                    for later in statements[index + 1 :]
                )
        return True

    def _assignment_is_last_step(self, statement: ast.stmt) -> bool:
        def has_walrus(node: ast.AST | None) -> bool:
            return node is not None and any(
                isinstance(n, newer_syntax.NamedExpr) for n in ast.walk(node)
            )

        if isinstance(statement, ast.Assign):
            first, *later = statement.targets
            return (
                self._is_flat_name_target(first, True)
                and all(isinstance(t, ast.Name) for t in later)
                and not has_walrus(statement.value)
            )  # each target is stored before the next unpacks, which can fail
        if isinstance(statement, ast.AugAssign):
            return isinstance(statement.target, ast.Name) and not has_walrus(
                statement.value
            )
        if isinstance(statement, ast.AnnAssign):
            return (
                isinstance(statement.target, ast.Name)
                and statement.value is not None
                and not has_walrus(statement.value)
            )
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            return len(statement.names) == 1
        return False

    def cannot_run_code(self) -> bool:
        """Whether the statements only copy names and constants into plain names, so no other code runs meanwhile.

        Nor can they raise, which would leave the function with only some of the writes done: every name they read is
        bound, and every unpacking gets as many items as it has targets.
        """
        return all(
            self.only_copies_plain_values(statement, frozenset())
            for statement in self.selection.statements
        )

    def only_copies_plain_values(
        self, statement: ast.stmt, may_be_unbound: frozenset[Symbol]
    ) -> bool:
        """Whether the statement only copies names and constants into plain names, so it runs no code and cannot raise.

        A name it reads must not be one of `may_be_unbound`.
        """

        def is_plain_value(node: ast.AST) -> bool:
            if isinstance(node, ast.Constant):
                return True
            if isinstance(node, ast.Name):
                return (
                    isinstance(node.ctx, ast.Load)
                    and self._read_cannot_raise(node)
                    and not any(
                        o.symbol in may_be_unbound
                        for o in self.module.occurrences_of_node(node)
                    )
                )
            if isinstance(node, (ast.Tuple, ast.List)):
                return isinstance(node.ctx, ast.Load) and all(
                    is_plain_value(e) for e in node.elts
                )
            return False

        annotations_are_evaluated = (
            not LAZY_ANNOTATIONS_AVAILABLE and self.scope.kind is not ScopeKind.FUNCTION
        )
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if not self._is_flat_name_target(target, False):
                    return False
                if not isinstance(target, ast.Name) and not (
                    isinstance(statement.value, (ast.Tuple, ast.List))
                    and len(statement.value.elts) == len(target.elts)  # type: ignore[attr-defined]
                ):
                    return False  # unpacking iterates the value, and raises on another number of items
            return is_plain_value(statement.value)
        if isinstance(statement, ast.AnnAssign):
            if not isinstance(statement.target, ast.Name) or not (
                statement.value is None or is_plain_value(statement.value)
            ):
                return False
            return not annotations_are_evaluated or is_plain_value(statement.annotation)
        return False

    def _read_cannot_raise(self, name: ast.Name) -> bool:
        """A local variable or parameter of the selection's function, which as an input must be bound before it.

        Not a global or a builtin: code may delete either, `python -S` lacks the builtins that site adds, and some
        exist on one platform only. Nor a free variable, which the function that owns it may delete.
        """
        occurrences = self.module.occurrences_of_node(name)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            return False
        symbol = occurrences[0].symbol
        return (
            symbol.kind is SymbolKind.BINDING
            and symbol.module == self.file.module_key
            and self.scope.kind is ScopeKind.FUNCTION
            and symbol.scope == self.scope.path
        )

    def free_variable_read_is_equivalent(self, symbol: Symbol) -> bool:
        """A free variable of an enclosing function, assigned only after the selection's function was defined.

        Passing it reads it before the expression runs instead of while it runs. That is the same when the
        expression is a straight line of reads and operators (nothing before the read can run other code or fail
        differently), the variable is read unconditionally, and no other code can assign it in between.
        """
        if self.is_statements:
            return False
        owner = self.scope_by_path[symbol.scope]
        if owner is self.scope or owner.kind not in (
            ScopeKind.FUNCTION,
            ScopeKind.LAMBDA,
        ):
            return False
        suspends = (ast.Yield, ast.YieldFrom, ast.Await, ast.AsyncFor, ast.AsyncWith)
        if any(isinstance(n, suspends) for n in ast.walk(owner.node)):
            return False
        allowed = (
            ast.Constant,
            ast.BinOp,
            ast.UnaryOp,
            ast.Tuple,
            ast.List,
            ast.operator,
            ast.unaryop,
            ast.cmpop,
            ast.expr_context,
        )
        for node in ast.walk(self.selection.expression):
            if isinstance(node, ast.Name):
                if not self._read_cannot_fail_differently(node):
                    return False
            elif isinstance(node, ast.Compare):
                if len(node.ops) != 1:
                    return False
            elif not isinstance(node, allowed):
                return False
        return True

    def _read_cannot_fail_differently(self, name: ast.Name) -> bool:
        for occurrence in self.module.occurrences_of_node(name):
            if occurrence.alternatives:
                return False
            symbol = occurrence.symbol
            if symbol.kind is SymbolKind.BUILTIN:
                return True
            if (
                symbol.kind is not SymbolKind.BINDING
                or not symbol.scope
                or symbol.module != self.file.module_key
            ):
                return False
            owner = self.scope_by_path[symbol.scope]
            if owner is not self.scope and owner.kind in (
                ScopeKind.FUNCTION,
                ScopeKind.LAMBDA,
            ):
                return True
            return self.bound_before(symbol)
        return False

    # ---- class bodies ----

    def check_class_namespace(self) -> None:
        """An expression in a class body reads the class namespace, which only a plain class keeps to the names we see."""
        class_node = self.scope_node
        assert isinstance(class_node, ast.ClassDef)
        for node in ast.walk(self.selection.anchor):
            if (
                isinstance(node, ast.Name)
                and node.id in _IMPLICIT_NAMES_OF_A_CLASS_BODY
            ):
                raise self.refuse(
                    Codes.DYNAMIC_CLASS_NAMESPACE,
                    f"{node.id} is an implicit name of the class body, which a lambda cannot see.",
                )
        start, end = (
            self.file.start_offset(class_node),
            self.file.end_offset(class_node),
        )
        for occurrence in self.index.within(start, end):
            symbol = occurrence.symbol
            if (
                symbol.kind is SymbolKind.BUILTIN
                and symbol.name in _DYNAMIC_BUILTINS_IN_FUNCTION
            ):
                raise self.refuse(
                    Codes.DYNAMIC_CLASS_NAMESPACE,
                    f"The class body uses {symbol.name}, so names may be in its namespace that the analysis cannot see.",
                )
        if not self.class_has_plain_namespace(class_node, set()):
            raise self.refuse(
                Codes.DYNAMIC_CLASS_NAMESPACE,
                "The class has a keyword (such as metaclass) or a base that is not a builtin or a plain class of this "
                "file, so a metaclass could give the class body a namespace with names the analysis cannot see.",
            )

    def class_has_plain_namespace(
        self, class_node: ast.ClassDef, seen: set[int]
    ) -> bool:
        if id(class_node) in seen or class_node.keywords:
            return False
        seen.add(id(class_node))
        for base in class_node.bases:
            if not isinstance(base, ast.Name):
                return False
            occurrences = self.module.occurrences_of_node(base)
            if not occurrences or occurrences[0].alternatives:
                return False
            symbol = occurrences[0].symbol
            if symbol.kind is SymbolKind.BUILTIN:
                if not isinstance(getattr(builtins, symbol.name, None), type):
                    return False
            elif (
                symbol.kind is SymbolKind.BINDING
                and symbol.module == self.file.module_key
            ):
                bindings = [
                    o
                    for o in self.bindings.occurrences_of(symbol)
                    if o.role in _WRITE_OR_DELETE_ROLES
                ]
                if (
                    len(bindings) != 1
                    or bindings[0].role is not OccurrenceRole.DEFINITION
                ):
                    return False
                definition = bindings[0].node
                if not isinstance(
                    definition, ast.ClassDef
                ) or not self.class_has_plain_namespace(definition, seen):
                    return False
            else:
                return False
        return True

    def check_returnable(self, symbol: Symbol) -> None:
        for occurrence in self.index.within(self.start, self.end):
            if (
                occurrence.symbol == symbol
                and occurrence.role is OccurrenceRole.DEFINITION
            ):
                raise self.refuse(
                    Codes.DECLARATION_ESCAPES,
                    f"{occurrence.source_name} is defined in the selection and used after it (or is a module attribute); "
                    "its qualified name would change.",
                )
        if self.cannot_run_code():
            return
        self.check_no_closure_observes(symbol)

    def check_no_closure_observes(self, symbol: Symbol) -> None:
        owner = self.scope_by_path[symbol.scope]
        for occurrence in self.bindings.occurrences_of(symbol):
            if self.inside(occurrence.start_offset) or not self.is_closure_between(
                occurrence.scope, owner
            ):
                continue
            if occurrence.start_offset < self.end or self.in_enclosing_loop(
                occurrence.start_offset
            ):
                raise self.refuse(
                    Codes.CLOSURE_OBSERVES_WRITTEN_VARIABLE,
                    f"A function, or code that runs late like one, uses {self.spelling(symbol)} outside the selection, which "
                    "assigns it; it could run in between.",
                )

    def check_module_variables(self, symbols: set[Symbol]) -> None:
        """Module variables are module attributes: code that runs during the selection could see them change later."""
        module_globals = [symbol for symbol in symbols if not symbol.scope]
        self.check_import_system_does_not_use(module_globals)
        self.check_no_variable_is_imported_lazily(module_globals)
        if self.cannot_run_code():
            return
        context = self.context
        for symbol in module_globals:
            for other, statement in imports_that_may_reach_by_another_module_name(
                self.workspace, self.file, symbol.name
            ):
                raise self.refuse(
                    RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                    f"{other.path}:{statement.lineno} may import {self.file.path} by another name, so it could read "
                    f"{symbol.name} while the statements run.",
                )
        for _, description, location in find_access_by_spelling(
            context, module_globals, also_when_only_seen=True
        ):
            if location is not None and self.runs_only_after_the_selection(location):
                continue
            raise self.refuse(
                Codes.DYNAMIC_SCOPE_ACCESS,
                f"The statements assign module variables, which {description} could read while they run.",
            )
        if module_globals and workspace_imports_main(context):
            raise self.refuse(
                Codes.MODULE_VARIABLE_VISIBLE_ELSEWHERE,
                "A file of the workspace uses __main__, which can be this module, so it could read or assign its variables while "
                "the statements run.",
            )
        for symbol in module_globals:
            for occurrence in self.bindings.occurrences:
                uses_symbol = self.bindings.may_use(occurrence, symbol)
                is_by_attribute = (
                    occurrence.symbol == symbol
                    and occurrence.role in _ROLES_THROUGH_A_MODULE
                )
                if uses_symbol and (
                    is_by_attribute
                    or occurrence.file != self.file.path
                    or occurrence.scope is not self.module.root_scope
                ):
                    raise self.refuse(
                        Codes.MODULE_VARIABLE_VISIBLE_ELSEWHERE,
                        f"{symbol.name} is also used by functions or other modules, which would see it change in a different order.",
                    )

    def runs_only_after_the_selection(self, location: Location) -> bool:
        """Whether the location is in a later statement of the module itself, outside every function and loop."""
        if location.file != self.file.path:
            return False
        offset = self.file.offset_of_position(location.start)
        if offset < self.end or self.in_enclosing_loop(offset):
            return False
        return not any(
            self.file.start_offset(scope.node)
            <= offset
            < self.file.end_offset(scope.node)
            for scope in self.module.scopes
            if scope is not self.module.root_scope and not runs_at_once(scope)
        )

    # ---- generating the text ----

    def check_import_system_does_not_use(self, module_globals: list[Symbol]) -> None:
        """An import reads `__package__`, `__path__` and others of the module, and binds a submodule in its package."""
        submodules = names_of_submodules(self.workspace, self.file)
        for symbol in module_globals:
            why = None
            if symbol.name.startswith("__") and symbol.name.endswith("__"):
                why = "has a name that Python looks up in the module"
            elif symbol.name in submodules:
                why = "is also the name of a submodule, whose import binds the same attribute of the package"
            if why is not None:
                raise self.refuse(
                    Codes.MODULE_VARIABLE_VISIBLE_ELSEWHERE,
                    f"{symbol.name} {why}, but the generated function would assign a variable of its own.",
                )

    def check_no_variable_is_imported_lazily(
        self, module_globals: list[Symbol]
    ) -> None:
        """Only an import at module level can be lazy, and passing a variable that one binds would load its module."""
        imports = [
            node
            for s in self.selection.statements
            for node in ast.walk(s)
            if isinstance(node, (ast.Import, ast.ImportFrom))
        ]
        lazy_file = workspace_makes_imports_lazy(self.workspace)
        for symbol in module_globals:
            for occurrence in self.bindings.binding_occurrences_of(symbol):
                if occurrence.role is OccurrenceRole.IMPORT_BINDING:
                    imports.append(self.parents[id(occurrence.node)])
        for statement in imports:
            if getattr(statement, "is_lazy", 0) or lazy_file is not None:
                why = (
                    "is lazy"
                    if lazy_file is None
                    else f"may be lazy, because of {lazy_file.path}"
                )
                raise self.refuse(
                    Codes.DECLARATION_ESCAPES,
                    f"The import on line {statement.lineno} {why}; the generated function would load the module earlier.",
                )

    def unused_name(self) -> str:
        texts = [self.text]
        if self.scope.kind is ScopeKind.MODULE:
            texts = [file.text for file in self.workspace.files.values()]
        number = 1
        while any(
            re.search(rf"(?<!\w)_extracted{number}(?!\w)", text) for text in texts
        ):
            number += 1
        return f"_extracted{number}"

    def generate(self, plan: Plan) -> tuple[str, int, str, str]:
        """Returns the new text, the offset of the generated function in it, its kind, and its name."""
        names = [self.spelling(symbol) for symbol in plan.parameters]
        arguments = ", ".join(names)
        if not self.is_statements:
            expression = self.selection.expression
            body = self.text[self.start : self.end]
            if isinstance(expression, ast.Tuple) and not is_fully_parenthesized(body):
                body = f"({body})"
            parameter_text = f" {arguments}" if arguments else ""
            call = f"(lambda{parameter_text}: {body})({arguments})"
            offset = 1
            parent = self.parents.get(id(expression))
            sole_generator_argument = (
                isinstance(expression, ast.GeneratorExp)
                and isinstance(parent, ast.Call)
                and len(parent.args) == 1
                and not parent.keywords
                and parent.args[0] is expression
            )
            if sole_generator_argument:
                call = f"({call})"
                offset = 2
            return call, offset, "lambda", "lambda"
        prefix = self.indentation_of_whole_statements()
        name = self.unused_name()
        first_line = self.file.position_of_offset(self.start).line
        region = self.text[self.start : self.region_end]
        newline = "\r\n" if "\r\n" in self.text else "\n"
        continuation_lines = string_continuation_lines(self.text)
        unit = "\t" if "\t" in prefix else _INDENT_UNIT
        pieces = []
        for index, line in enumerate(lines_with_endings(region)):
            content = line.rstrip("\r\n")
            ending = line[len(content) :]
            if index == 0:
                pieces.append(prefix + unit + content + ending)
            elif content.strip() == "" or first_line + index in continuation_lines:
                pieces.append(line)
            else:
                pieces.append(
                    ("\t" if content.startswith("\t") else unit) + content + ending
                )
        returned = ", ".join(self.spelling(symbol) for symbol in plan.returned)
        header = f"def {name}({arguments}):{newline}"
        tail = ""
        if plan.returned:
            tail += f"{newline}{prefix}{unit}return {returned}"
        call = self.calling_statement(
            plan, self.call_of_generated_function(name, arguments)
        )
        tail += f"{newline}{prefix}{call}"
        return header + "".join(pieces) + tail, 0, "def", name

    def indentation_of_whole_statements(self) -> str:
        """The indentation of the selected statements, which must fill their lines; sets where the replaced text ends,
        which is after a comment on the last line.
        """
        if self.text.startswith("elif", self.start) and isinstance(
            self.selection.statements[0], ast.If
        ):
            raise self.refuse(
                RefusalCodes.INVALID_SELECTION,
                "An elif clause is part of the if statement before it.",
            )
        last = self.selection.statements[-1]
        first_line = self.file.position_of_offset(self.start).line
        prefix = self.text[self.file.line_start_offset(first_line) : self.start]
        if prefix.strip() != "":
            raise self.refuse(
                RefusalCodes.INVALID_SELECTION,
                "The first selected statement does not start its line.",
            )
        if continues_the_line_before(
            self.file, self.file.line_start_offset(first_line)
        ):
            raise self.refuse(
                RefusalCodes.INVALID_SELECTION,
                "The first selected statement continues the line before it, after a backslash.",
            )
        last_end = self.file.end_offset(last)
        last_line_end = self.file.line_text_end_offset(
            self.file.position_of_offset(last_end).line
        )
        rest = self.text[last_end:last_line_end]
        if rest.strip() == "":
            self.region_end = last_end
        elif rest.lstrip().startswith("#"):
            self.region_end = last_line_end
            while self.text[self.region_end - 1] in " \t":
                self.region_end -= 1
        else:
            raise self.refuse(
                RefusalCodes.INVALID_SELECTION,
                "Another statement follows the selection on its last line.",
            )
        return prefix

    def calling_statement(self, plan: Plan, call: str) -> str:
        if plan.returned:
            returned = ", ".join(self.spelling(symbol) for symbol in plan.returned)
            return f"{returned} = {call}"
        if self.passes_the_result_on():
            return f"return {call}"
        return call

    def passes_the_result_on(self) -> bool:
        """An async generator cannot return a value, not even None; the call is its last statement, so it ends there anyway."""
        return self.returns_from_the_function and not self.is_in_an_async_generator()

    def call_of_generated_function(self, name: str, arguments: str) -> str:
        return f"{name}({arguments})"

    # ---- verification and result ----

    def finish(
        self, new_text: str, generated_offset: int, kind: str, name: str, plan: Plan
    ) -> Result:
        edit = self.workspace.edit(
            self.file.path, self.start, self.region_end, new_text
        )
        new_workspace = verify_edits(
            self.workspace,
            [edit],
            edited_regions_are_rewritten=True,
            returned_imports=self.imports_returned_by(plan),
        )
        generated = self.verify_no_captures(
            new_workspace, self.start + generated_offset, kind, name, plan
        )
        self.verify_same_code(new_workspace, edit, generated, plan)
        return Success(self.workspace.root_text, (edit,))

    def imports_returned_by(self, plan: Plan) -> frozenset[Symbol]:
        """The names that an import in the selection binds and the generated function returns like a variable."""
        return frozenset(
            o.symbol
            for o in self.index.within(self.start, self.end)
            if o.role is OccurrenceRole.IMPORT_BINDING and o.symbol in plan.returned
        )

    @staticmethod
    def _verification_failed(message: str) -> RefusalError:
        return RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, message)

    def verify_no_captures(
        self, new_workspace: Workspace, offset: int, kind: str, name: str, plan: Plan
    ) -> ast.Lambda | ast.FunctionDef:
        failed = self._verification_failed
        new_file = new_workspace.file(self.file.path)
        node_type = ast.Lambda if kind == "lambda" else ast.FunctionDef
        generated = None
        for node in ast.walk(new_file.tree):
            if isinstance(node, node_type) and new_file.start_offset(node) == offset:
                generated = node
                break
        if generated is None:
            raise failed("The generated function cannot be found in the edited file.")
        new_bindings = analyze_workspace(new_workspace)
        new_module = new_bindings.modules[new_file.module_key]
        new_scope = new_module.scope_of(generated)
        if new_scope is None:
            raise failed("The generated function has no scope.")
        original_global_names = {
            symbol.name
            for o in self.index.within(self.start, self.end)
            for symbol in (o.symbol, *o.alternatives)
            if symbol.kind in (SymbolKind.BUILTIN, SymbolKind.UNRESOLVED_NAME)
            or (
                symbol.kind is SymbolKind.BINDING
                and symbol.module == self.file.module_key
                and not symbol.scope
            )
        }
        path = new_scope.path
        new_index = OccurrenceIndex(new_module.occurrences)
        for occurrence in new_index.within(
            new_file.start_offset(generated), new_file.end_offset(generated)
        ):
            if (
                occurrence.node is generated
                or occurrence.role is OccurrenceRole.KEYWORD_ARGUMENT
            ):
                continue  # the keyword of a call names a parameter of the callee, and looks up no variable
            for symbol in [occurrence.symbol, *occurrence.alternatives]:
                is_global_lookup = not symbol.scope and (
                    symbol.kind is not SymbolKind.BINDING
                    or symbol.module == new_file.module_key
                )
                if (
                    symbol.kind is SymbolKind.BINDING
                    and symbol.module == new_file.module_key
                    and symbol.scope
                ):
                    if symbol.scope[: len(path)] != path:
                        raise failed(
                            f"{occurrence.source_name} is captured by the generated function."
                        )
                elif (
                    is_global_lookup
                    and occurrence.role in _READ_ROLES
                    and symbol.name not in original_global_names
                ):
                    raise failed(
                        f"{occurrence.source_name} became a global lookup in the generated function."
                    )
        text = new_file.text
        parameters = tuple(symbol.name for symbol in plan.parameters)
        if kind == "lambda":
            # The symbol table gives only the line of a lambda, and others on the line may have the same parameters.
            marker = "_marker"
            while marker in text:
                marker += "_"
            after_keyword = offset + len("lambda")
            comma = ", " if parameters else ""
            text = f"{text[:after_keyword]} {marker}{comma}{text[after_keyword:]}"
            parameters = (marker, *parameters)
        try:
            table = symtable.symtable(text, new_file.path, "exec")
        except SyntaxError as error:
            raise failed(
                f"The symbol table of the edited file cannot be built: {error}"
            ) from error
        found = False
        stack = list(table.get_children())
        while stack:
            current = stack.pop()
            stack.extend(current.get_children())
            names = ("lambda", "<lambda>") if kind == "lambda" else (name,)
            if current.get_type() != "function" or current.get_name() not in names:
                continue
            if (
                current.get_lineno() != generated.lineno
                or _parameters_of(current) != parameters
            ):
                continue
            found = True
            if current.get_frees():
                raise failed(
                    f"The generated function has free variables: {', '.join(current.get_frees())}."
                )
            for symbol in current.get_symbols():
                if symbol.is_declared_global():
                    raise failed(
                        f"The generated function declares {symbol.get_name()} global."
                    )
        if not found:
            raise failed(
                "The generated function is missing from the symbol table of the edited file."
            )
        return generated

    def verify_same_code(
        self,
        new_workspace: Workspace,
        edit: TextEdit,
        generated: ast.Lambda | ast.FunctionDef,
        plan: Plan,
    ) -> None:
        """The generated function holds the selection's code, in order, and every other name is one that we wrote."""
        new_file = new_workspace.file(self.file.path)
        after = analyze_workspace(new_workspace)
        new_scope = after.modules[new_file.module_key].scope_of(generated)
        assert new_scope is not None

        def inner(symbol: Symbol) -> Symbol:
            return self.symbol_in_generated_function(new_scope, symbol)

        check = self.moved_code_check(after, [edit], new_scope, plan)
        parents = parent_map(new_file.tree)
        generated_body = (
            generated.body
            if isinstance(generated, ast.FunctionDef)
            else [generated.body]
        )
        old_roots = self.selected_roots()
        for old_root, new_root in zip(old_roots, generated_body):
            check.compare(old_root, new_root)
        added = generated_body[len(old_roots) :]
        if isinstance(generated, ast.Lambda):
            call = parents[id(generated)]
        else:
            check.accept_generated(
                generated, OccurrenceRole.DEFINITION, self.symbol_here(generated.name)
            )
            siblings = next(
                block
                for block in _statement_blocks(new_file.tree)
                if generated in block
            )
            old_siblings = next(
                block
                for block in _statement_blocks(self.file.tree)
                if old_roots[0] in block
            )
            if (
                len(siblings) != len(old_siblings) - len(old_roots) + 2
                or generated.decorator_list
                or generated.returns
            ):
                raise moved_code_changed(
                    "the edit is not one plain function and one statement that calls it."
                )
            call = self.verify_names_passed_back(
                check, siblings[siblings.index(generated) + 1], added, plan, inner
            )
            if not isinstance(call, ast.Call):
                raise moved_code_changed("the generated function is not called.")
            check.accept_generated(
                call.func, OccurrenceRole.READ, self.symbol_here(generated.name)
            )
        self.verify_arguments_are_the_parameters(check, generated, call, plan, inner)
        check.check_every_name_is_accounted_for(
            [(self.start, self.start + len(edit.new_text))]
        )

    def selected_roots(self) -> list[ast.AST]:
        return list(self.selection.statements) or [self.selection.expression]  # type: ignore[list-item]

    @staticmethod
    def symbol_in_generated_function(new_scope: Scope, symbol: Symbol) -> Symbol:
        return Symbol(SymbolKind.BINDING, symbol.module, new_scope.path, symbol.name)

    def moved_code_check(
        self,
        after: WorkspaceBindings,
        edits: list[TextEdit],
        new_scope: Scope,
        plan: Plan,
    ) -> MovedCodeCheck:
        """Compares names of the selection with names of the generated function, whose scope is new_scope."""
        shifter = OffsetShifter(self.workspace.edit_spans(edits)[self.file.path])
        mapped_outside = symbols_after_edits(self.bindings, {self.file.path: shifter})
        self.symbol_after_edits = mapped_outside
        became_local = {*plan.parameters, *self.writes}

        def inner(symbol: Symbol) -> Symbol:
            return self.symbol_in_generated_function(new_scope, symbol)

        def is_same(old: Symbol, new: Symbol) -> bool:
            is_local_here = (
                old.kind is SymbolKind.BINDING and old.module == self.file.module_key
            )
            if is_local_here and any(
                self.inside(key.start_offset) for key in old.scope
            ):
                kinds_inside = [
                    key.kind for key in old.scope if self.inside(key.start_offset)
                ]
                return (
                    new.name == old.name
                    and new.scope[: len(new_scope.path)] == new_scope.path
                    and [key.kind for key in new.scope[len(new_scope.path) :]]
                    == kinds_inside
                )
            is_scratch = (
                is_local_here and bool(old.scope) and old.scope == self.scope.path
            )
            if (
                old in became_local
                or is_scratch
                or (is_local_here and self.is_ephemeral_here(old))
            ):
                return new == inner(old)
            return new == mapped_outside(old)

        return MovedCodeCheck(
            self.bindings, after, self.file.path, self.file.path, is_same
        )

    def verify_arguments_are_the_parameters(
        self,
        check: MovedCodeCheck,
        generated: ast.Lambda | ast.FunctionDef,
        call: ast.AST,
        plan: Plan,
        inner: Callable[[Symbol], Symbol],
    ) -> None:
        generated_arguments = list(ast.iter_child_nodes(generated.args))
        if not isinstance(call, ast.Call) or call.keywords:
            raise moved_code_changed(
                "the generated function is not called with positional arguments."
            )
        if len(generated_arguments) != len(plan.parameters) or len(call.args) != len(
            plan.parameters
        ):
            raise moved_code_changed(
                "the generated function has other parameters or arguments."
            )
        for parameter, argument, symbol in zip_strict(
            generated_arguments, call.args, plan.parameters
        ):
            check.accept_generated(parameter, OccurrenceRole.PARAMETER, inner(symbol))
            check.accept_generated(
                argument, OccurrenceRole.READ, self.symbol_after_edits(symbol)
            )

    def is_ephemeral_here(self, symbol: Symbol) -> bool:
        return (
            self.is_statements
            and not symbol.scope
            and not self.scope.path
            and bool(self.bindings.binding_occurrences_of(symbol))  # not `__name__`
            and self.is_ephemeral_module_name(symbol)
        )

    def symbol_here(self, name: str) -> Symbol:
        return Symbol(SymbolKind.BINDING, self.file.module_key, self.scope.path, name)

    def verify_names_passed_back(
        self,
        check: MovedCodeCheck,
        calling_statement: ast.stmt,
        added: list[ast.stmt],
        plan: Plan,
        inner: Callable[[Symbol], Symbol],
    ) -> ast.Call:
        """`a, b = _extracted1(...)` takes `return a, b`: the same names in the same order. Returns the call."""

        def names_in(expression: ast.expr) -> list[ast.expr]:
            return (
                list(expression.elts)
                if isinstance(expression, ast.Tuple)
                else [expression]
            )

        value = calling_statement.value  # type: ignore[attr-defined]
        if plan.returned:
            assigns = (
                isinstance(calling_statement, ast.Assign)
                and len(calling_statement.targets) == 1
            )
            if (
                len(added) != 1
                or not isinstance(added[0], ast.Return)
                or added[0].value is None
                or not assigns
            ):
                raise moved_code_changed(
                    "the generated function does not end with one return."
                )
            returned_names = names_in(added[0].value)
            [target] = calling_statement.targets  # type: ignore[attr-defined]
            for name, target_name, symbol in zip_strict(
                returned_names, names_in(target), plan.returned
            ):
                check.accept_generated(name, OccurrenceRole.READ, inner(symbol))
                check.accept_generated(
                    target_name, OccurrenceRole.WRITE, self.symbol_after_edits(symbol)
                )
        elif added or not isinstance(
            calling_statement,
            ast.Return if self.passes_the_result_on() else ast.Expr,
        ):
            raise moved_code_changed(
                "the generated function has more statements than the selection."
            )
        return value.value if isinstance(value, ast.YieldFrom) else value


@returning_refusals
def extract_iife(request: ExtractIifeRequest, workspace: Workspace) -> Result:
    if request.all_occurrences:
        from riktigrefactor.extract_iife_every_occurrence import (
            extract_function_that_every_occurrence_calls,
        )

        return extract_function_that_every_occurrence_calls(request, workspace)
    check_selection_pattern(request, workspace)
    return Extraction(request, workspace).extract()


def _add_iife_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--all",
        action="store_true",
        help="make one function for the selected expression, and call it at every occurrence in the function around it, "
        "or refuse",
    )
    command.add_argument(
        "--new-name", help="with --all: the name of the function, a new local variable"
    )


DESCRIPTOR = RefactoringDescriptor(
    name="extract-iife",
    is_experimental=False,
    help="Extract Non-capturing Lambda / IIFE: wrap a selection in an immediately-invoked function",
    location_kind=OverRange("the selection"),
    request_class=ExtractIifeRequest,
    run=extract_iife,
    request_from_options=lambda location, options: ExtractIifeRequest(
        location.file,
        location.start,
        location.end,
        location.selection_pattern,
        required_name(options, "newName") if "newName" in options else None,
        true_or_false_option(options, ALL_OCCURRENCES_OPTION),
    ),
    add_command_line_options=_add_iife_options,
    request_from_command_line=lambda location, arguments: ExtractIifeRequest(
        location.file,
        location.start,
        location.end,
        location.selection_pattern,
        arguments.new_name,
        arguments.all,
    ),
)


def _nodes_that_run_in_the_same_function(node: ast.AST) -> Iterable[ast.AST]:
    """Without the bodies of nested functions and classes, but with their decorators, bases, and default values.

    Of a comprehension, only its first iterable: up to Python 3.7, a `yield` in the rest makes the comprehension a generator,
    not the function.
    """
    yield node
    if isinstance(node, _COMPREHENSION_NODES):
        yield from _nodes_that_run_in_the_same_function(node.generators[0].iter)
        return
    if isinstance(node, (*_FUNCTION_NODES, ast.ClassDef, ast.Lambda)):
        body = node.body if isinstance(node.body, list) else [node.body]
    else:
        body = []
    for child in ast.iter_child_nodes(node):
        if not any(child is statement for statement in body):
            yield from _nodes_that_run_in_the_same_function(child)


def _parameters_of(function: symtable.Function) -> tuple[str, ...]:
    if sys.version_info < (3, 6):  # get_parameters has another order
        return tuple(
            name for name in function._table.varnames[: len(function.get_parameters())]
        )
    return tuple(function.get_parameters())
