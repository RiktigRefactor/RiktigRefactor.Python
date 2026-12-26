"""Finds the code that may change something that an expression reads, for a place where the expression's value is kept.

Everything counts as a change but the little that is listed here. A list of the ways to change an object is never
complete, and neither is one of the functions that change nothing: a property, a handler of `logging`, or an `__str__` of
the program can run in many of them.
"""

from __future__ import annotations

import ast
from collections.abc import Collection, Iterable, Iterator, Sequence

from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.literals import is_immutable_literal
from riktigrefactor.plain_values import holds_only_plain_values, is_plain_value
from riktigrefactor.semantics import (
    BINDING_ROLES,
    OccurrenceRole,
    Symbol,
    SymbolKind,
    is_dunder_name,
)
from riktigrefactor.workspace import SourceFile

_FUNCTIONS_THAT_GIVE_A_PLAIN_VALUE = (
    "abs", "bool", "chr", "float", "int", "len", "max", "min", "ord", "repr", "round", "str",
)  # fmt: skip
"""Of a plain value; and `len` also of a new list."""
_FUNCTIONS_THAT_CHANGE_SOMETHING = {
    "add", "append", "appendleft", "clear", "delattr", "difference_update", "discard", "extend", "extendleft",
    "heapify", "heappop", "heappush", "heappushpop", "heapreplace", "insert", "insort", "insort_left", "insort_right",
    "intersection_update", "next", "pop", "popitem", "popleft", "remove", "reverse", "rotate", "send", "setattr",
    "setdefault", "shuffle", "sort", "symmetric_difference_update", "update",
}  # fmt: skip
_LOGGING_FUNCTIONS = {"critical", "debug", "error", "info", "warning"}
_NAMES_THAT_REPLACE_THE_OUTPUT = {
    "__stdout__", "capsys", "capfd", "displayhook", "redirect_stdout", "stdout",
}  # fmt: skip
_NAMES_THAT_ADD_CODE_TO_LOGGING = {
    "Filter", "Formatter", "Handler", "addFilter", "addHandler", "assertLogs", "caplog", "disable", "makeRecord",
    "setLogRecordFactory", "setLoggerClass",
}  # fmt: skip
_WAYS_TO_READ_AN_ATTRIBUTE_WITH_CODE = {"__getattr__", "__getattribute__"}
_WAYS_TO_READ_AN_ELEMENT_WITH_CODE = {"__getitem__", "__missing__", "defaultdict"}
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_IDENTITY = (ast.Is, ast.IsNot)


def changes_between(
    context: AnalyzedWorkspace,
    file: SourceFile,
    expression: ast.expr,
    occurrences: Sequence[ast.expr],
    statements: Sequence[ast.stmt],
    end: int,
    runs_after: Collection[int],
) -> Iterator[ast.AST]:
    """The code in the statements, from the one of the first occurrence on, that may change an object that the expression
    reads. `end` is where the last occurrence ends, and `runs_after` has the `id` of each node before that which still runs
    later.
    """
    check = _Middle(context, file, occurrences, end, runs_after)
    reads = check.what_is_read_by(expression)
    if reads is not None:
        for occurrence in occurrences:
            yield from (
                node for node in ast.walk(occurrence) if _changes_something(node)
            )
        for statement in statements:
            yield from check.changes_in(statement, may_only_calculate=reads)


def _changes_something(node: ast.AST) -> bool:
    """`prices.pop()` in the expression itself, by the name of the function."""
    if not isinstance(node, ast.Call):
        return False
    name = getattr(node.func, "attr", getattr(node.func, "id", None))
    return name in _FUNCTIONS_THAT_CHANGE_SOMETHING


class _Middle:
    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        occurrences: Sequence[ast.expr],
        end: int,
        runs_after: Collection[int],
    ) -> None:
        self.context = context
        self.file = file
        self.occurrences = {id(occurrence) for occurrence in occurrences}
        self.end = end
        self.runs_after = runs_after
        self.may_only_calculate = False
        self.globals = IndependentExpressions(context)
        self.words: set[str] = set()
        """Every name, attribute and string of the workspace."""
        self.names_in_classes: set[str] = set()
        """What the class bodies of the workspace define, apart from plain values."""
        self.has_special_methods = False
        for other in context.workspace.files.values():
            for node in ast.walk(other.tree):
                self._note(node)

    def _note(self, node: ast.AST) -> None:
        for name in ("id", "attr", "name", "arg"):
            word = getattr(node, name, None)
            if isinstance(word, str):
                self.words.update(word.split("."))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            self.words.update(node.value.split(".")[-1:])
        if not isinstance(node, ast.ClassDef):
            return
        for statement in ast.walk(node):
            if isinstance(statement, _FUNCTIONS):
                self.names_in_classes.add(statement.name)
                self.has_special_methods |= is_dunder_name(statement.name) and (
                    statement.name != "__init__"
                )
            elif isinstance(statement, ast.Assign) and not is_immutable_literal(
                statement.value
            ):
                self.names_in_classes.update(
                    target.id
                    for target in statement.targets
                    if isinstance(target, ast.Name)
                )

    # ---- what the expression reads ---------------------------------------------------------------------------

    def what_is_read_by(self, expression: ast.expr) -> bool | None:
        """None when nothing can change it; else whether it runs code, which may read anything."""
        if self._is_plain(expression):
            return None
        if isinstance(expression, ast.Name) and self._is_local(expression):
            return None  # which object the variable holds; its assignments are found elsewhere
        for node in ast.walk(expression):
            is_read_plainly = (
                isinstance(node, (ast.Name, ast.Constant, ast.expr_context))
                or (isinstance(node, ast.Attribute) and self._reads_no_code(node))
                or (isinstance(node, ast.Subscript) and self._reads_no_code(node))
                or (
                    isinstance(node, (ast.operator, ast.unaryop, ast.boolop, ast.cmpop))
                )
                or (
                    isinstance(
                        node,
                        (ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp),
                    )
                    and not self.has_special_methods
                )
                or isinstance(node, (ast.Tuple, ast.List, ast.Slice))
            )
            if not is_read_plainly:
                return True
        return False

    def _reads_no_code(self, node: ast.expr) -> bool:
        """Reading the attribute or the element runs no code of the workspace."""
        if isinstance(node, ast.Attribute):
            return node.attr not in self.names_in_classes and self.words.isdisjoint(
                _WAYS_TO_READ_AN_ATTRIBUTE_WITH_CODE
            )
        return self.words.isdisjoint(_WAYS_TO_READ_AN_ELEMENT_WITH_CODE)

    # ---- statements ------------------------------------------------------------------------------------------

    def changes_in(
        self, statement: ast.stmt, *, may_only_calculate: bool
    ) -> Iterator[ast.AST]:
        self.may_only_calculate = may_only_calculate
        yield from self._changes_in_statement(statement)

    def _changes_in_statement(self, statement: ast.AST) -> Iterator[ast.AST]:
        """Every statement inside is looked at by itself, so that each change has its own place."""
        if self.file.start_offset(statement) >= self.end:
            return
        parts: Iterable[ast.expr | None]
        if isinstance(statement, (ast.Expr, ast.Return)):
            parts = [statement.value]
        elif isinstance(statement, ast.Assign):
            parts = [statement.value]
            for target in statement.targets:
                yield from self._changes_by_assigning(target)
        elif isinstance(statement, ast.AnnAssign):
            parts = [statement.value]
            yield from self._changes_by_assigning(statement.target)
        elif isinstance(statement, ast.AugAssign):
            parts = [statement.value]
            if id(statement) not in self.runs_after and not (
                self._is_plain(statement.target) and self._is_plain(statement.value)
            ):
                yield statement
        elif isinstance(statement, (ast.If, ast.While)):
            parts = [statement.test]
            if not self._runs_after_or_ends(statement.test):
                if not self._has_plain_truth(statement.test):
                    yield statement.test
                    parts = []
        elif isinstance(statement, ast.For):
            parts = []
            yield from self._changes_by_assigning(statement.target)
            if self._runs_after_or_ends(statement.iter):
                parts = [statement.iter]
            elif not self._is_known_to_be_iterated(statement.iter):
                yield statement.iter
        elif isinstance(statement, ast.Raise):
            parts = [statement.exc, statement.cause]
        elif isinstance(statement, (ast.Try, ast.Pass, ast.Break, ast.Continue)):
            parts = []
        else:
            yield statement
            return
        for part in parts:
            if part is not None:
                yield from self._changes_in_expression(part)
        for block in ("body", "handlers", "orelse", "finalbody"):
            for inner in getattr(statement, block, []):
                if isinstance(inner, ast.ExceptHandler):
                    if inner.type is not None:
                        yield from self._changes_in_expression(inner.type)
                    for one in inner.body:
                        yield from self._changes_in_statement(one)
                else:
                    yield from self._changes_in_statement(inner)

    def _runs_after_or_ends(self, node: ast.expr) -> bool:
        """The condition or the iterable holds the last occurrence, so what the statement does with it comes after."""
        return any(id(inner) in self.occurrences for inner in ast.walk(node)) and (
            self.file.end_offset(node) >= self.end
        )

    def _changes_by_assigning(self, target: ast.expr) -> Iterator[ast.AST]:
        if id(target) in self.runs_after:
            return
        if isinstance(target, (ast.Tuple, ast.List)):
            for item in target.elts:
                yield from self._changes_by_assigning(item)
        elif isinstance(target, ast.Subscript):
            is_harmless = (
                not self.may_only_calculate
                and self._is_new(target.value)
                and self._is_plain(target.slice)
            )
            if not is_harmless:
                yield target
        elif not (isinstance(target, ast.Name) and self._is_local(target)):
            yield target

    # ---- expressions -----------------------------------------------------------------------------------------

    def _changes_in_expression(self, node: ast.expr) -> Iterator[ast.AST]:
        """The innermost places that may run code of the program, or change something."""
        if (
            id(node) in self.occurrences
            or self.file.start_offset(node) >= self.end
            or self._is_plain(node)
        ):
            return
        if id(node) in self.runs_after:
            is_harmless = True
        elif isinstance(node, ast.Lambda):
            return
        elif isinstance(node, (ast.Attribute, ast.Subscript)):
            is_harmless = self._reads_no_code(node) and (
                isinstance(node, ast.Attribute)
                or isinstance(node.slice, ast.Slice)
                or self._is_plain(node.slice)
            )
        elif isinstance(node, ast.Call):
            if self._is_a_harmless_call(node):
                return
            is_harmless = False
        elif isinstance(node, (ast.BoolOp, ast.UnaryOp, ast.IfExp, ast.Compare)):
            is_harmless = self._has_plain_truth(node) or (
                isinstance(node, ast.IfExp) and self._has_plain_truth(node.test)
            )
        elif isinstance(node, ast.Dict):
            is_harmless = all(
                key is not None and self._is_plain(key) for key in node.keys
            )
        else:
            is_harmless = isinstance(
                node, (ast.Name, ast.Tuple, ast.List, ast.Slice)
            )  # an f-string, a set, an operator and a comprehension may run special methods
        if not is_harmless:
            yield node
            return
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.keyword):
                child = child.value
            if isinstance(child, ast.expr):
                yield from self._changes_in_expression(child)

    def _is_a_harmless_call(self, call: ast.Call) -> bool:
        arguments = [*call.args, *(keyword.value for keyword in call.keywords)]
        are_plain = all(
            self._is_plain(argument) or id(argument) in self.runs_after
            for argument in arguments
        )
        function = call.func
        if isinstance(function, ast.Attribute) and self._is_new(function.value):
            return (
                not self.may_only_calculate
                and function.attr == "append"
                and len(arguments) == 1
                and not any(True for _ in self._changes_in_expression(arguments[0]))
            )
        origin = origin_of_expression(self.context, self.file, function)
        if origin is None:
            return False
        if origin.kind is SymbolKind.BUILTIN:
            if not self._is_for_good(function):
                return False
            if origin.name == "print":
                return (
                    are_plain
                    and not self.may_only_calculate
                    and all(one.arg in ("sep", "end") for one in call.keywords)
                    and self.words.isdisjoint(_NAMES_THAT_REPLACE_THE_OUTPUT)
                )
            value = getattr(__import__("builtins"), origin.name, None)
            is_an_exception = isinstance(value, type) and issubclass(value, Exception)
            return are_plain and is_an_exception
        return (
            are_plain
            and not self.may_only_calculate
            and origin.kind is SymbolKind.EXTERNAL
            and origin.module == "logging"
            and origin.name in _LOGGING_FUNCTIONS
            and not call.keywords
            and self.words.isdisjoint(_NAMES_THAT_ADD_CODE_TO_LOGGING)
        )

    def _has_plain_truth(self, node: ast.expr) -> bool:
        """Testing it runs no code of a class: it is a plain value, or `a is None`, or `and`, `or` and `not` of these."""
        if isinstance(node, ast.BoolOp):
            return all(map(self._has_plain_truth, node.values))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return self._has_plain_truth(node.operand)
        if isinstance(node, ast.Compare):
            if all(isinstance(operator, _IDENTITY) for operator in node.ops):
                return True
        return self._is_plain(node)

    def _is_known_to_be_iterated(self, node: ast.expr) -> bool:
        if (
            isinstance(node, ast.Call)
            and not node.keywords
            and all(map(self._is_plain, node.args))
        ):
            origin = origin_of_expression(self.context, self.file, node.func)
            return (
                origin is not None
                and (origin.kind, origin.name) == (SymbolKind.BUILTIN, "range")
                and self._is_for_good(node.func)
            )
        return self._is_plain(node) or self._is_new(node)

    # ---- values ----------------------------------------------------------------------------------------------

    def _is_plain(self, node: ast.expr) -> bool:
        """A number, a string or the like, which nothing can change, by an operation that runs no code of a class."""
        if isinstance(node, ast.JoinedStr):
            return all(
                isinstance(part, ast.Constant)
                or (
                    self._is_plain(part.value)
                    and (part.format_spec is None or self._is_plain(part.format_spec))
                )
                for part in node.values
            )
        if isinstance(node, ast.Compare):
            return all(map(self._is_plain, (node.left, *node.comparators)))
        if isinstance(node, ast.UnaryOp):
            return self._is_plain(node.operand)
        if isinstance(node, ast.BinOp):
            return self._is_plain(node.left) and self._is_plain(node.right)
        if isinstance(node, (ast.BoolOp, ast.IfExp, ast.Tuple)):
            return all(
                self._is_plain(child)
                for child in ast.iter_child_nodes(node)
                if isinstance(child, ast.expr)
            )
        if isinstance(node, ast.Call):
            origin = origin_of_expression(self.context, self.file, node.func)
            return (
                origin is not None
                and origin.kind is SymbolKind.BUILTIN
                and origin.name in _FUNCTIONS_THAT_GIVE_A_PLAIN_VALUE
                and self._is_for_good(node.func)
                and not node.keywords
                and (
                    all(map(self._is_plain, node.args))
                    or (origin.name == "len" and all(map(self._is_new, node.args)))
                )
            )
        if isinstance(node, ast.Name):
            return self._is_plain_variable(node)
        return is_plain_value(node, self._is_plain_variable)

    def _is_plain_variable(self, name: ast.Name) -> bool:
        symbol = self._symbol(name)
        if symbol is None or symbol.kind is not SymbolKind.BINDING:
            return False
        if symbol.is_module_global:
            return self._is_a_constant(symbol)
        return self._is_local(name) and holds_only_plain_values(
            self.context, self.file, symbol
        )

    def _is_a_constant(self, symbol: Symbol) -> bool:
        """`RATE` after `RATE = 1.25`, also where another file imports it."""
        bindings = self.context.bindings
        chain = bindings.alias_chain(symbol)
        definitions = bindings.binding_occurrences_of(chain[-1])
        if len(definitions) != 1 or not all(
            one.is_module_global and self.globals.is_bound_once_for_good(one)
            for one in chain
        ):
            return False
        statement = self.context.parents.of(
            self.context.file(definitions[0].file), definitions[0].node
        )
        return isinstance(statement, ast.Assign) and is_immutable_literal(
            statement.value
        )

    def _symbol(self, name: ast.expr) -> Symbol | None:
        occurrences = self.context.bindings.module_of_file(
            self.file.path
        ).occurrences_of_node(name)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            return None
        return occurrences[0].symbol

    def _is_local(self, name: ast.expr) -> bool:
        """A variable of a function that only the function itself assigns."""
        symbol = self._symbol(name)
        if symbol is None or symbol.kind is not SymbolKind.BINDING or not symbol.scope:
            return False
        return all(
            occurrence.scope.path == symbol.scope
            for occurrence in self.context.bindings.occurrences_of(symbol)
            if occurrence.role in BINDING_ROLES
            or occurrence.role
            in (OccurrenceRole.DELETE, OccurrenceRole.NONLOCAL_DECLARATION)
        )

    def _is_for_good(self, function: ast.expr) -> bool:
        return isinstance(function, ast.Name) and self.globals.is_stable_name(
            self.file, function
        )

    def _is_new(self, node: ast.expr) -> bool:
        """A variable that only holds lists or dicts that the function made with `[]`, `{}`, `list()` or `dict()`, and that
        is only used to append, to assign or read an element, to loop, and for its length: nothing else can have it.
        """
        symbol = self._symbol(node) if isinstance(node, ast.Name) else None
        if symbol is None or not self._is_local(node):
            return False
        return all(
            self._is_given_a_new_object(occurrence.node)
            if occurrence.role in BINDING_ROLES
            else occurrence.scope.path == symbol.scope
            and self._keeps_the_object(occurrence.node)
            for occurrence in self.context.bindings.occurrences_of(symbol)
        )

    def _is_given_a_new_object(self, target: ast.AST) -> bool:
        statement = self.context.parents.of(self.file, target)
        if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
            return False
        value = statement.value
        if isinstance(value, (ast.List, ast.Dict)):
            return statement.targets[0] is target
        origin = (
            origin_of_expression(self.context, self.file, value.func)
            if isinstance(value, ast.Call) and not value.args and not value.keywords
            else None
        )
        return (
            origin is not None
            and origin.kind is SymbolKind.BUILTIN
            and origin.name in ("dict", "list")
            and self._is_for_good(value.func)  # type: ignore[attr-defined]
        )

    def _keeps_the_object(self, read: ast.AST) -> bool:
        """Whether nothing else has the object after this use."""
        parents = self.context.parents
        parent = parents.of(self.file, read)
        if isinstance(parent, ast.Subscript):
            return parent.value is read and not isinstance(parent.slice, ast.Slice)
        if isinstance(parent, ast.For):
            return parent.iter is read
        if isinstance(parent, ast.Attribute):
            around = parents.of(self.file, parent)
            return (
                parent.attr == "append"
                and isinstance(around, ast.Call)
                and around.func is parent
            )
        return (
            isinstance(parent, ast.Call)
            and getattr(parent.func, "id", None) == "len"
            and self._is_for_good(parent.func)
        ) or isinstance(parent, ast.Return)
