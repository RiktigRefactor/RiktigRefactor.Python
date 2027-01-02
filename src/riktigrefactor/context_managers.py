"""Which `with` statements certainly let every exception go on, so that the code after them runs only when their body has
run to its end.
"""

from __future__ import annotations

import ast

from riktigrefactor import newer_syntax
from riktigrefactor.class_families import classes_below
from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.compared_strings import reads_of
from riktigrefactor.definite_assignment import never_suppresses
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_set_from_outside import why_global_may_be_set_from_outside
from riktigrefactor.own_scope import FUNCTIONS, nodes_of_the_scope
from riktigrefactor.semantics import (
    OccurrenceRole,
    Symbol,
    SymbolKind,
)
from riktigrefactor.strings_as_types import is_in_a_type_hint
from riktigrefactor.suspect_calls import suspect_used_by
from riktigrefactor.uses_of_paths import SuspectPaths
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
"""Their `__exit__` returns None or False, whatever the arguments, apart from those that `_may_supply_a_manager` finds."""
_NAMES_THAT_SET_ATTRIBUTES = {
    "__dict__", "__getattr__", "__getattribute__", "__new__", "__setattr__", "__setstate__",
}  # fmt: skip
_FUNCTIONS_THAT_SET_ATTRIBUTES = SuspectPaths(
    "builtins.delattr",
    "builtins.object.__delattr__",
    "builtins.object.__setattr__",
    "builtins.setattr",
    "builtins.vars",
    "*.__delattr__",
    "*.__setattr__",
    "*.delattr",
    "*.setattr",
    "*.vars",
)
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
                and not _may_supply_a_manager(call, origin.name)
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
        """`self._lock` in a method of a class whose objects get their attributes only by assignments that are written, when
        whatever the workspace assigns to an attribute of that name is known.
        """
        owner = self._class_whose_object_is(file, attribute.value)
        if owner is None or not self._sets_attributes_only_by_assignment(file, owner):
            return False
        is_assigned_in_the_class = False
        nodes_of_the_class = {id(node) for node in ast.walk(owner)}
        for other in self.context.workspace.files.values():
            for node in ast.walk(other.tree):
                if isinstance(node, ast.Constant) and node.value == attribute.attr:
                    return False
                is_in_the_class = id(node) in nodes_of_the_class
                if (
                    isinstance(node, ast.Attribute)
                    and node.attr == attribute.attr
                    and not isinstance(node.ctx, ast.Load)
                ) or (is_in_the_class and attribute.attr in _names_bound_by(node)):
                    if not self._is_assigned_a_known_one(other, node):
                        return False
                    is_assigned_in_the_class |= is_in_the_class
        return is_assigned_in_the_class

    def _class_whose_object_is(
        self, file: SourceFile, node: ast.expr
    ) -> ast.ClassDef | None:
        """The class, for the first parameter of one of its methods, which nothing assigns again."""
        if not isinstance(node, ast.Name):
            return None
        bindings = self.context.bindings
        occurrences = bindings.module_of_file(file.path).occurrences_of_node(node)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            return None
        assigned = bindings.binding_occurrences_of(occurrences[0].symbol)
        if len(assigned) != 1 or assigned[0].role is not OccurrenceRole.PARAMETER:
            return None
        method = assigned[0].scope.node
        if (
            not isinstance(method, FUNCTIONS)
            or method.decorator_list
            or assigned[0].node not in [*method.args.args[:1]]
        ):
            return None
        owner = self.context.parents.of(file, method)
        return owner if isinstance(owner, ast.ClassDef) else None

    def _sets_attributes_only_by_assignment(
        self, file: SourceFile, owner: ast.ClassDef
    ) -> bool:
        if owner.bases or owner.keywords or owner.decorator_list:
            return False
        for node in ast.walk(owner):
            names = {getattr(node, name, None) for name in ("id", "attr", "name")}
            if names & _NAMES_THAT_SET_ATTRIBUTES or suspect_used_by(
                self.context, file, node, _FUNCTIONS_THAT_SET_ATTRIBUTES
            ):
                return False
        return not (
            self._may_be_used_as_a_base(file, owner)
            and classes_below(self.context, owner)
        )

    def _may_be_used_as_a_base(self, file: SourceFile, owner: ast.ClassDef) -> bool:
        """Some use of the class, or of an attribute with its name, may give the class itself to other code."""
        module = self.context.bindings.module_of_file(file.path)
        [definition] = module.occurrences_of_node(owner)
        uses = [
            (self.context.file(read.file), read.node)
            for read in reads_of(self.context, definition.symbol)
        ]
        uses += [
            (other, node)
            for other in self.context.workspace.files.values()
            for node in ast.walk(other.tree)
            if isinstance(node, ast.Attribute) and node.attr == owner.name
        ]
        return not all(self._keeps_the_class_to_itself(*use) for use in uses)

    def _keeps_the_class_to_itself(self, file: SourceFile, node: ast.AST) -> bool:
        """`Owner()`, `Owner.name`, `isinstance(x, Owner)`, and a type hint."""
        parent = self.context.parents.of(file, node)
        if isinstance(parent, ast.Attribute):
            return True
        if isinstance(parent, ast.Call):
            called = self.context.bindings.meanings.of_expression(file, parent.func)
            return parent.func is node or called.certain == Symbol(
                SymbolKind.BUILTIN, "", (), "isinstance"
            )
        return is_in_a_type_hint(self.context, file, node)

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
        is_set_elsewhere = self._may_be_replaced("__exit__") or any(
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
        if self._may_be_replaced("contextmanager"):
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


def _names_bound_by(node: ast.AST) -> tuple[str | None, ...]:
    if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
        return (node.id,)
    if isinstance(node, ast.alias):
        return (node.asname or node.name,)
    return (getattr(node, "name", None),)


def _may_supply_a_manager(call: ast.Call, name: str) -> bool:
    """`threading.Condition(lock)` leaves `__exit__` to the lock, and `sqlite3.connect(path, factory=Connection)` makes the
    object that the argument says.
    """
    if any(isinstance(argument, ast.Starred) for argument in call.args) or any(
        keyword.arg in (None, "factory") for keyword in call.keywords
    ):
        return True
    if name == "Condition":
        return bool(call.args or call.keywords)
    return name == "connect" and len(call.args) > 1


def _is_a_yield(node: ast.AST) -> bool:
    return isinstance(node, (ast.Yield, ast.YieldFrom))
