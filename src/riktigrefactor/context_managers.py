"""Which `with` statements certainly let every exception go on, so that the code after them runs only when their body has
run to its end.
"""

from __future__ import annotations

import ast

from riktigrefactor import newer_syntax
from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.definite_assignment import never_suppresses
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_set_from_outside import why_global_may_be_set_from_outside
from riktigrefactor.own_scope import FUNCTIONS, nodes_of_the_scope
from riktigrefactor.semantics import (
    BINDING_ROLES,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
)
from riktigrefactor.workspace import SourceFile

_MANAGERS_OF_THE_STANDARD_LIBRARY = {
    "bz2.open", "codecs.open", "concurrent.futures.ProcessPoolExecutor", "concurrent.futures.ThreadPoolExecutor",
    "contextlib.closing", "contextlib.nullcontext", "contextlib.redirect_stderr", "contextlib.redirect_stdout",
    "decimal.localcontext", "gzip.open", "io.open", "lzma.open", "os.scandir", "socket.create_connection",
    "socket.socket", "sqlite3.connect", "subprocess.Popen", "tarfile.open", "tempfile.NamedTemporaryFile",
    "tempfile.SpooledTemporaryFile", "tempfile.TemporaryDirectory", "tempfile.TemporaryFile",
    "threading.BoundedSemaphore", "threading.Condition", "threading.Lock", "threading.RLock", "threading.Semaphore",
    "zipfile.ZipFile",
}  # fmt: skip
"""Their `__exit__` returns None or False."""
_TRY_NODES = (ast.Try, *((ast.TryStar,) if hasattr(ast, "TryStar") else ()))


def lets_exceptions_through(
    context: AnalyzedWorkspace, file: SourceFile, statement: ast.AST
) -> bool:
    """For a `with` of files, locks and the like, of objects of a class of the workspace whose `__exit__` returns nothing,
    and of a `contextlib.contextmanager` of the workspace whose `yield` is in no `try` with an `except`.
    """
    return _Managers(context).let_exceptions_through(file, statement)


class _Managers:
    def __init__(self, context: AnalyzedWorkspace) -> None:
        self.context = context
        self._being_checked: list[int] = []

    def let_exceptions_through(self, file: SourceFile, statement: ast.AST) -> bool:
        if not isinstance(statement, ast.With):
            return False
        module = self.context.bindings.module_of_file(file.path)
        if never_suppresses(self.context, module, statement):
            return True
        return all(self._is_known(file, item.context_expr) for item in statement.items)

    def _is_known(self, file: SourceFile, manager: ast.expr) -> bool:
        if isinstance(manager, ast.Call):
            return self._makes_a_known_one(file, manager)
        if isinstance(manager, ast.Name):
            return self._holds_a_known_one(file, manager)
        if isinstance(manager, ast.Attribute):
            return self._is_own_attribute_with_a_known_one(file, manager)
        return False

    def _makes_a_known_one(self, file: SourceFile, call: ast.expr | None) -> bool:
        if not isinstance(call, ast.Call):
            return False
        opens_a_file = ast.With(
            items=[ast.withitem(context_expr=call, optional_vars=None)], body=[]
        )
        module = self.context.bindings.module_of_file(file.path)
        if never_suppresses(self.context, module, opens_a_file):
            return True
        origin = origin_of_expression(self.context, file, call.func)
        if origin is None:
            return False
        if origin.kind is SymbolKind.EXTERNAL:
            return (
                f"{origin.module}.{origin.name}" in _MANAGERS_OF_THE_STANDARD_LIBRARY
                and not self._may_be_replaced(origin.name)
            )
        definitions = self.context.bindings.binding_occurrences_of(origin)
        if len(definitions) != 1 or not self._is_for_good(origin):
            return False
        definition, definition_file = (
            definitions[0].node,
            self.context.file(definitions[0].file),
        )
        if isinstance(definition, ast.ClassDef):
            return self._class_returns_nothing_from_exit(definition_file, definition)
        return isinstance(definition, ast.FunctionDef) and (
            self._is_a_generator_that_catches_nothing(definition_file, definition)
        )

    def _may_be_replaced(self, name: str) -> bool:
        """`threading.Lock = FakeLock`, or a string for `mock.patch`."""
        last = name.rpartition(".")[2]
        return any(
            (
                isinstance(node, ast.Attribute)
                and node.attr == last
                and not isinstance(node.ctx, ast.Load)
            )
            or (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value.rpartition(".")[2] == last
            )
            for other in self.context.workspace.files.values()
            for node in ast.walk(other.tree)
        )

    def _is_for_good(self, symbol: Symbol) -> bool:
        if not symbol.is_module_global:
            return True
        file = self.context.bindings.modules[symbol.module].file
        return (
            why_global_may_be_set_from_outside(self.context, file, symbol.name) is None
        )

    def _holds_a_known_one(self, file: SourceFile, name: ast.Name) -> bool:
        """`lock` after `lock = threading.Lock()`, when everything that is assigned to it is known."""
        origin = origin_of_expression(self.context, file, name)
        if origin is None or origin.kind is not SymbolKind.BINDING:
            return False
        bindings = self.context.bindings.binding_occurrences_of(origin)
        return (
            bool(bindings)
            and self._is_for_good(origin)
            and all(
                self._is_assigned_a_known_one(
                    self.context.file(binding.file), binding.node
                )
                for binding in bindings
            )
        )

    def _is_assigned_a_known_one(self, file: SourceFile, target: ast.AST) -> bool:
        statement = self.context.parents.of(file, target)
        is_the_target = (
            isinstance(statement, ast.Assign)
            and any(target is one for one in statement.targets)
        ) or (isinstance(statement, ast.AnnAssign) and statement.target is target)
        return is_the_target and self._makes_a_known_one(file, statement.value)  # type: ignore[union-attr]

    def _is_own_attribute_with_a_known_one(
        self, file: SourceFile, attribute: ast.Attribute
    ) -> bool:
        """`self._lock`, when whatever the workspace assigns to an attribute of that name is known."""
        if not (isinstance(attribute.value, ast.Name) and attribute.value.id == "self"):
            return False
        is_assigned = False
        for other in self.context.workspace.files.values():
            for node in ast.walk(other.tree):
                if isinstance(node, ast.Constant) and node.value == attribute.attr:
                    return False
                if (
                    isinstance(node, ast.Attribute)
                    and node.attr == attribute.attr
                    and not isinstance(node.ctx, ast.Load)
                ):
                    if not self._is_assigned_a_known_one(other, node):
                        return False
                    is_assigned = True
        for occurrence in self.context.bindings.occurrences:
            if (
                occurrence.symbol.name == attribute.attr
                and occurrence.role in BINDING_ROLES
                and occurrence.symbol.scope
                and occurrence.symbol.scope[-1].kind is ScopeKind.CLASS
            ):
                if not self._is_assigned_a_known_one(
                    self.context.file(occurrence.file), occurrence.node
                ):
                    return False
                is_assigned = True
        return is_assigned

    def _class_returns_nothing_from_exit(
        self, file: SourceFile, definition: ast.ClassDef
    ) -> bool:
        if definition.decorator_list or definition.keywords or definition.bases:
            return False
        methods = [
            statement
            for statement in ast.walk(definition)
            if isinstance(statement, FUNCTIONS)
            and statement.name in ("__exit__", "__new__")
        ]
        is_set_elsewhere = any(
            occurrence.source_name == "__exit__"
            and occurrence.role not in (OccurrenceRole.DEFINITION, OccurrenceRole.READ)
            for occurrence in self.context.bindings.occurrences
        )
        if len(methods) != 1 or is_set_elsewhere or methods[0] not in definition.body:
            return False
        [method] = methods
        return (
            isinstance(method, ast.FunctionDef)
            and method.name == "__exit__"
            and not method.decorator_list
            and all(
                node.value is None
                or (isinstance(node.value, ast.Constant) and not node.value.value)
                for node in nodes_of_the_scope(method.body)
                if isinstance(node, ast.Return)
            )
            and not any(map(_is_a_yield, nodes_of_the_scope(method.body)))
        )

    def _is_a_generator_that_catches_nothing(
        self, file: SourceFile, function: ast.FunctionDef
    ) -> bool:
        if len(function.decorator_list) != 1 or id(function) in self._being_checked:
            return False
        origin = origin_of_expression(self.context, file, function.decorator_list[0])
        if origin is None or (origin.kind, origin.module, origin.name) != (
            SymbolKind.EXTERNAL,
            "contextlib",
            "contextmanager",
        ):
            return False
        nodes = list(nodes_of_the_scope(function.body))
        self._being_checked.append(id(function))
        try:
            return any(map(_is_a_yield, nodes)) and all(
                self._lets_an_exception_out(file, function, node)
                for node in nodes
                if _is_a_yield(node)
            )
        finally:
            self._being_checked.pop()

    def _lets_an_exception_out(
        self, file: SourceFile, function: ast.FunctionDef, node: ast.AST
    ) -> bool:
        """Whether what the body of the `with` raises, which the `yield` raises, leaves the generator."""
        if not isinstance(node, ast.Yield):
            return False
        around = self.context.parents.of(file, node)
        while around is not None and around is not function:
            if isinstance(around, _TRY_NODES) and (
                around.handlers
                or any(
                    isinstance(inner, (ast.Return, ast.Break, ast.Continue))
                    or _is_a_yield(inner)
                    for inner in nodes_of_the_scope(around.finalbody)
                )
            ):
                return False
            if isinstance(around, (ast.With, ast.AsyncWith)) and not (
                self.let_exceptions_through(file, around)
            ):
                return False
            if isinstance(around, newer_syntax.NamedExpr):
                return False
            around = self.context.parents.of(file, around)
        return True


def _is_a_yield(node: ast.AST) -> bool:
    return isinstance(node, (ast.Yield, ast.YieldFrom))
