"""Which variables of a scope are certainly assigned at each point of its statements (definite assignment)."""

from __future__ import annotations

import ast
import bisect
from collections.abc import Callable, Iterable
from typing import FrozenSet, Union

from riktigrefactor import newer_syntax
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_set_from_outside import why_name_may_not_be_the_builtin
from riktigrefactor.semantics import (
    ModuleBindings,
    Occurrence,
    OccurrenceRole,
    ScopeKey,
    Symbol,
    SymbolKind,
)
from riktigrefactor.source_statements import statement_start
from riktigrefactor.workspace import SourceFile

READ_ROLES = frozenset(
    {OccurrenceRole.READ, OccurrenceRole.AUGMENTED_WRITE, OccurrenceRole.DELETE}
)
WRITE_ROLES = frozenset(
    {
        OccurrenceRole.WRITE,
        OccurrenceRole.AUGMENTED_WRITE,
        OccurrenceRole.DEFINITION,
        OccurrenceRole.IMPORT_BINDING,
        OccurrenceRole.EXCEPT_NAME,
        OccurrenceRole.MATCH_CAPTURE,
    }
)
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_COMPREHENSION_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_LOOP_NODES = (ast.For, ast.AsyncFor, ast.While)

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


def is_try_star(statement: ast.AST) -> bool:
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


class AssignmentFlow:
    """A conservative definite-assignment analysis of the variables of one scope (an under-approximation).

    It records the reads that may happen before an assignment, and snapshots the state before chosen statements.
    """

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        module: ModuleBindings,
        index: OccurrenceIndex,
        owner_path: tuple[ScopeKey, ...],
        constant_conditions_decide: bool = False,
        lets_exceptions_through: Callable[[ast.AST], bool] | None = None,
    ) -> None:
        """`constant_conditions_decide` makes the code after `while True:` without a `break` unreachable; the caller has to
        look for a `break` in a `finally` clause, which can end the loop where this sees no way out.
        `lets_exceptions_through` tells whether a `with` statement never suppresses an exception; else only one that opens
        files counts.
        """
        self.constant_conditions_decide = constant_conditions_decide
        self.lets_exceptions_through = lets_exceptions_through or (
            lambda statement: never_suppresses(context, module, statement)
        )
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
                    occurrence.role in READ_ROLES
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
                if occurrence.role in WRITE_ROLES and self.owned(occurrence):
                    symbols.add(occurrence.symbol)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                symbols |= self.target_symbols(element)
        elif isinstance(target, ast.Starred):
            symbols |= self.target_symbols(target.value)
        return symbols

    def deleted_in(self, statements: Iterable[ast.AST]) -> set[Symbol]:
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
            if self.lets_exceptions_through(statement):
                return body_end
            after = self._union(
                state, self.targets_bound_before_anything_is_suppressed(statement)
            )
            return None if after is None else after - self.deleted_in(statement.body)
        if isinstance(statement, (ast.Try, newer_syntax.TryStar)):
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
        if self.constant_conditions_decide and isinstance(node, ast.Constant):
            return (state, None) if node.value else (None, state)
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

    def _loop(
        self,
        statement: ast.While | ast.For | ast.AsyncFor,
        state_at_end: State,
        body_state: State,
    ) -> State:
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

    def _try(self, statement: ast.Try | newer_syntax.TryStar, state: State) -> State:
        breaks_before = len(self.break_states[-1]) if self.break_states else 0
        body_end = self.block(statement.body, state)
        body_end = self.block(statement.orelse, body_end)
        handler_start = (
            None if state is None else state - self.deleted_in(statement.body)
        )
        ends = [body_end]
        handlers_are_exclusive = not is_try_star(statement)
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
                at_break = recorded[index]
                if at_break is not None:
                    recorded[index] = at_break - deleted_by_finally
        if statement.finalbody:
            unsafe = self.deleted_in(
                [*statement.body, *statement.orelse, *statement.handlers]
            )  # a handler also unbinds the name it binds with `as`
            self.block(statement.finalbody, None if state is None else state - unsafe)
            recording, self.recording = self.recording, False
            try:
                return self.block(statement.finalbody, after_try)
            finally:
                self.recording = recording
        return after_try

    def _match(self, statement: newer_syntax.Match, state: State) -> State:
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


def never_suppresses(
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
