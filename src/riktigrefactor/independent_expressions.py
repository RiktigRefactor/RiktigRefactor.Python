"""Whether two expressions can be evaluated in either order with the same result.

They can when one of them is stable: it has no effect, it cannot fail, and nothing that the other one runs can change
its value. Everything that is not proven stable counts as an expression that may do anything, since reading a global
may raise `NameError`, and an attribute, an operator, or a subscript may run any code.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator

from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.module_import_effects import (
    names_of_submodules,
    workspace_makes_imports_lazy,
)
from riktigrefactor.names_set_from_outside import (
    code_may_set_builtin,
    why_global_may_be_set_from_outside,
    why_global_may_be_unbound,
    why_name_may_not_be_the_builtin,
)
from riktigrefactor.semantics import (
    BINDING_ROLES,
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
)
from riktigrefactor.soft_keywords import is_keyword
from riktigrefactor.workspace import SourceFile

_NUMBERS = (int, float, complex)
_COMPREHENSIONS_THAT_RUN_AT_ONCE = (ast.ListComp, ast.SetComp, ast.DictComp)
_BUILTIN_GENERICS = {"dict", "frozenset", "list", "set", "tuple", "type"}
_TYPING_GENERICS_OF_ONE_TYPE = {
    "AbstractSet", "Awaitable", "Collection", "Container", "Deque", "FrozenSet", "Iterable", "Iterator", "List",
    "MutableSequence", "MutableSet", "Optional", "Sequence", "Set", "Type",
}  # fmt: skip
_TYPING_GENERICS_OF_TWO_TYPES = {"DefaultDict", "Dict", "Mapping", "MutableMapping"}
_TYPING_NAMES = {
    *_TYPING_GENERICS_OF_ONE_TYPE,
    *_TYPING_GENERICS_OF_TWO_TYPES,
    "Any",
    "Callable",
    "Tuple",
    "Union",
}
_TYPING_NAMES_THAT_NEED_ARGUMENTS = {"Optional", "Union"}
_PLAIN_METACLASSES = {
    ("abc", "ABCMeta"),
    ("builtins", "type"),
    ("enum", "EnumMeta"),
    ("enum", "EnumType"),
}


class IndependentExpressions:
    def __init__(self, context: AnalyzedWorkspace) -> None:
        self.context = context
        self.bindings = context.bindings
        self._is_stable_global: dict[Symbol, bool] = {}
        self._is_stable_builtin: dict[tuple[str, str], bool] = {}
        self._may_be_replaced: dict[str, bool] = {}

    def are_independent(
        self, file: SourceFile, first: ast.expr, second: ast.expr
    ) -> bool:
        return self._is_stable_beside(file, first, second) or self._is_stable_beside(
            file, second, first
        )

    def is_stable_name(self, file: SourceFile, name: ast.Name) -> bool:
        """Whether reading the name cannot fail, and gives the value that the code around it last assigned."""
        return self._variables_of_stable_name(file, name) is not None

    def are_independent_annotations(
        self, file: SourceFile, first: ast.expr, second: ast.expr
    ) -> bool:
        return (
            self.are_independent(file, first, second)
            or self._is_a_type(file, first)
            or self._is_a_type(file, second)
        )

    def _is_stable_beside(
        self, file: SourceFile, expression: ast.expr, other: ast.expr
    ) -> bool:
        variables = self._variables_of_stable(file, expression)
        return variables is not None and variables.isdisjoint(
            self._variables_bound_by(file, other)
        )

    def _variables_bound_by(
        self, file: SourceFile, expression: ast.expr
    ) -> set[Symbol]:
        module = self.bindings.module_of_file(file.path)
        return {
            occurrence.symbol
            for node in ast.walk(expression)
            for occurrence in module.occurrences_of_node(node)
            if occurrence.role in BINDING_ROLES
        }

    def _variables_of_stable(
        self, file: SourceFile, expression: ast.expr
    ) -> set[Symbol] | None:
        """The variables that a stable expression reads and that `:=` beside it could assign; None when not stable."""
        if isinstance(expression, ast.Constant):
            return set()
        if isinstance(expression, ast.UnaryOp):
            is_signed_number = (
                isinstance(expression.op, (ast.UAdd, ast.USub))
                and isinstance(expression.operand, ast.Constant)
                and type(expression.operand.value) in _NUMBERS
            )
            return set() if is_signed_number else None
        if isinstance(expression, ast.Lambda):
            has_defaults = expression.args.defaults or any(expression.args.kw_defaults)
            return None if has_defaults else set()
        if isinstance(expression, (ast.Tuple, ast.List)):
            variables: set[Symbol] = set()
            for element in expression.elts:
                found = self._variables_of_stable(file, element)
                if found is None:
                    return None
                variables |= found
            return variables
        if isinstance(expression, ast.Name):
            return self._variables_of_stable_name(file, expression)
        return None

    def _variables_of_stable_name(
        self, file: SourceFile, name: ast.Name
    ) -> set[Symbol] | None:
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(name)
        if len(occurrences) != 1:
            return None
        [occurrence] = occurrences
        symbol = occurrence.symbol
        if (
            occurrence.role is not OccurrenceRole.READ
            or occurrence.alternatives
            or occurrence.scope.kind is ScopeKind.CLASS
        ):
            return None
        if symbol.kind is SymbolKind.BUILTIN:
            return set() if self._is_certainly_the_builtin(occurrence) else None
        if self._may_import_what_replaced_a_builtin(symbol):
            return None
        if symbol.is_module_global:
            return set() if self.is_bound_once_for_good(symbol) else None
        if symbol.kind is SymbolKind.BINDING:
            return self._variables_of_stable_local(file, occurrence)
        return None

    def _may_import_what_replaced_a_builtin(self, symbol: Symbol) -> bool:
        """`from builtins import len as size`, which may run after `builtins.len = other`."""
        origin = self.bindings.origin_of(symbol)
        if origin.kind is not SymbolKind.BUILTIN:
            return False
        if origin.name not in self._may_be_replaced:
            self._may_be_replaced[origin.name] = code_may_set_builtin(
                self.context, origin.name
            )
        return self._may_be_replaced[origin.name]

    def _is_certainly_the_builtin(self, occurrence: Occurrence) -> bool:
        key = occurrence.file, occurrence.symbol.name
        if key not in self._is_stable_builtin:
            self._is_stable_builtin[key] = (
                why_name_may_not_be_the_builtin(self.context, occurrence) is None
            )
        return self._is_stable_builtin[key]

    def is_bound_once_for_good(self, symbol: Symbol) -> bool:
        if symbol not in self._is_stable_global:
            self._is_stable_global[symbol] = self._find_is_bound_once_for_good(symbol)
        return self._is_stable_global[symbol]

    def _find_is_bound_once_for_good(self, symbol: Symbol) -> bool:
        file = self.bindings.modules[symbol.module].file
        definitions = self.bindings.binding_occurrences_of(symbol)
        if len(definitions) != 1:
            return False
        if definitions[0].role is OccurrenceRole.IMPORT_BINDING and (
            self._is_lazily_imported(file, definitions[0])
        ):
            return False
        return (
            symbol.name not in names_of_submodules(self.context.workspace, file)
            and why_global_may_be_unbound(self.context, symbol) is None
            and why_global_may_be_set_from_outside(self.context, file, symbol.name)
            is None
            and not self._a_module_may_be_reloaded()
        )

    def _is_lazily_imported(self, file: SourceFile, binding: Occurrence) -> bool:
        """Reading the name then runs the module that it imports."""
        statement = self.context.parents.of(file, binding.node)
        return bool(getattr(statement, "is_lazy", False)) or (
            workspace_makes_imports_lazy(self.context.workspace) is not None
        )

    def _a_module_may_be_reloaded(self) -> bool:
        return any(
            occurrence.source_name == "reload"
            for occurrence in self.bindings.occurrences
        )

    def _variables_of_stable_local(
        self, file: SourceFile, occurrence: Occurrence
    ) -> set[Symbol] | None:
        symbol = occurrence.symbol
        if any(
            other.role in (OccurrenceRole.DELETE, OccurrenceRole.EXCEPT_NAME)
            for other in self.bindings.occurrences_of(symbol)
        ):
            return None
        definitions = self.bindings.binding_occurrences_of(symbol)
        if len(definitions) == 1 and definitions[0].role in (
            OccurrenceRole.PARAMETER,
            OccurrenceRole.TYPE_PARAMETER,
        ):
            return set()
        if any(
            other.scope.path != symbol.scope or self._runs_later(file, other.node)
            for other in definitions
        ):
            return None  # a function or a generator expression inside may assign it
        scope = occurrence.scope
        while scope.path != symbol.scope:
            if (
                not isinstance(scope.node, _COMPREHENSIONS_THAT_RUN_AT_ONCE)
                or scope.parent is None
            ):
                return None
            scope = scope.parent
        if scope.kind is ScopeKind.CLASS or not (
            any(other.role is OccurrenceRole.PARAMETER for other in definitions)
            or self._is_bound_before(file, occurrence, scope.node)
        ):
            return None
        return {symbol}

    def _runs_later(self, file: SourceFile, node: ast.AST) -> bool:
        """`:=` in a generator expression assigns a variable of the function whenever something asks for a value."""
        parent = self.context.parents.of(file, node)
        while parent is not None and not isinstance(parent, ast.stmt):
            if isinstance(parent, ast.GeneratorExp):
                return True
            parent = self.context.parents.of(file, parent)
        return False

    def _is_bound_before(
        self, file: SourceFile, read: Occurrence, scope_node: ast.AST
    ) -> bool:
        """A statement before the one that reads the variable, in a block around it, or the header of that block binds it."""
        node = read.node
        parent = self.context.parents.of(file, node)
        while parent is not None and node is not scope_node:
            if any(
                self._binds(file, bound, read.symbol)
                for bound in _bound_before(parent, node)
            ):
                return True
            node, parent = parent, self.context.parents.of(file, parent)
        return False

    def _binds(self, file: SourceFile, node: ast.AST, symbol: Symbol) -> bool:
        module = self.bindings.module_of_file(file.path)
        return any(
            occurrence.symbol == symbol and occurrence.role in BINDING_ROLES
            for occurrence in module.occurrences_of_node(node)
        )

    # ---- annotations ---------------------------------------------------------------------------------------

    def _is_a_type(self, file: SourceFile, annotation: ast.expr) -> bool:
        """Evaluating it makes a type, such as `Optional[str]` or `dict[str, int]`, and cannot fail."""
        if isinstance(annotation, ast.Constant):
            return annotation.value is None or (
                isinstance(annotation.value, str)
                and annotation.value.isidentifier()
                and not is_keyword(annotation.value)
            )
        if isinstance(annotation, (ast.Name, ast.Attribute)):
            name = self._typing_name(file, annotation)
            if name is not None:
                return name not in _TYPING_NAMES_THAT_NEED_ARGUMENTS
            return self._is_a_plain_class(file, annotation)
        if isinstance(annotation, ast.Subscript):
            return self._is_a_generic_type(file, annotation)
        return (
            isinstance(annotation, ast.BinOp)
            and isinstance(annotation.op, ast.BitOr)
            and self._is_a_type(file, annotation.left)
            and self._is_a_type(file, annotation.right)
            and any(
                not isinstance(side, ast.Constant)
                for side in (annotation.left, annotation.right)
            )
            and not any(
                isinstance(side, ast.Constant) and isinstance(side.value, str)
                for side in (annotation.left, annotation.right)
            )
        )

    def _is_a_generic_type(self, file: SourceFile, annotation: ast.Subscript) -> bool:
        index = annotation.slice
        arguments = index.elts if isinstance(index, ast.Tuple) else [index]
        if not arguments:
            return False
        name = self._typing_name(file, annotation.value)
        if name == "Callable":
            return len(arguments) == 2 and self._are_types_of_callable(file, *arguments)
        builtin_generic = self._builtin_generic_name(file, annotation.value)
        if name == "Tuple" or builtin_generic == "tuple":
            if len(arguments) == 2 and _is_ellipsis(arguments[1]):
                arguments = arguments[:1]
            return self._are_types(file, arguments)
        if name == "Union" or builtin_generic is not None:
            return self._are_types(file, arguments)
        expected = {
            **dict.fromkeys(_TYPING_GENERICS_OF_ONE_TYPE, 1),
            **dict.fromkeys(_TYPING_GENERICS_OF_TWO_TYPES, 2),
        }.get(name or "")
        return expected == len(arguments) and self._are_types(file, arguments)

    def _are_types_of_callable(
        self, file: SourceFile, parameters: ast.expr, result: ast.expr
    ) -> bool:
        parameter_types = parameters.elts if isinstance(parameters, ast.List) else []
        return (
            isinstance(parameters, ast.List) or _is_ellipsis(parameters)
        ) and self._are_types(file, [*parameter_types, result])

    def _are_types(self, file: SourceFile, expressions: list[ast.expr]) -> bool:
        return all(self._is_a_type(file, expression) for expression in expressions)

    def _typing_name(self, file: SourceFile, expression: ast.expr) -> str | None:
        """`Optional` of `Optional` or `typing.Optional`, when reading it cannot fail."""
        base = expression.value if isinstance(expression, ast.Attribute) else expression
        if self._variables_of_stable(file, base) is None:
            return None
        origin = origin_of_expression(self.context, file, expression)
        if (
            origin is None
            or origin.kind is not SymbolKind.EXTERNAL
            or origin.module != "typing"
            or origin.name not in _TYPING_NAMES
        ):
            return None
        return origin.name

    def _builtin_generic_name(
        self, file: SourceFile, expression: ast.expr
    ) -> str | None:
        if not isinstance(expression, ast.Name):
            return None
        origin = origin_of_expression(self.context, file, expression)
        if (
            origin is None
            or origin.kind is not SymbolKind.BUILTIN
            or origin.name not in _BUILTIN_GENERICS
            or self._variables_of_stable(file, expression) is None
        ):
            return None
        return origin.name

    def _is_a_plain_class(self, file: SourceFile, expression: ast.expr) -> bool:
        """A class whose metaclass has no code of the program, by a name whose reading cannot fail."""
        if (
            not isinstance(expression, ast.Name)
            or self._variables_of_stable(file, expression) is None
        ):
            return False
        origin = origin_of_expression(self.context, file, expression)
        if origin is None:
            return False
        if _is_a_standard_class(self.context, origin):
            return True
        definitions = self.bindings.binding_occurrences_of(origin)
        if len(definitions) != 1 or not isinstance(definitions[0].node, ast.ClassDef):
            return False
        definition = definitions[0].node
        definition_file = self.context.file(definitions[0].file)
        base_origins = [
            origin_of_expression(self.context, definition_file, base)
            for base in definition.bases
        ]
        return (
            not definition.keywords
            and all(
                self._is_dataclass_decorator(definition_file, decorator)
                for decorator in definition.decorator_list
            )
            and all(
                base is not None and _is_a_standard_class(self.context, base)
                for base in base_origins
            )
        )

    def _is_dataclass_decorator(self, file: SourceFile, decorator: ast.expr) -> bool:
        if isinstance(decorator, ast.Call):
            decorator = decorator.func
        origin = origin_of_expression(self.context, file, decorator)
        return origin == Symbol(SymbolKind.EXTERNAL, "dataclasses", (), "dataclass")


def _is_a_standard_class(context: AnalyzedWorkspace, origin: Symbol) -> bool:
    found = standard_object(context, origin)
    if found is None or not found.is_class:
        return False
    metaclass = context.workspace.target.metaclass_of(found)
    return (metaclass.module, metaclass.path) in _PLAIN_METACLASSES


def _is_ellipsis(expression: ast.expr) -> bool:
    return isinstance(expression, ast.Constant) and expression.value is Ellipsis


def _bound_before(parent: ast.AST, node: ast.AST) -> Iterator[ast.AST]:
    """The nodes of the parent whose names are certainly bound when the node runs."""
    for _, value in ast.iter_fields(parent):
        if isinstance(value, list) and _is_one_of(node, value):
            for statement in value[: _index_of(value, node)]:
                yield from _bound_by_statement(statement)
    if isinstance(parent, (ast.For, ast.AsyncFor)) and _is_one_of(node, parent.body):
        yield from _names_in_target(parent.target)
    if isinstance(parent, (ast.With, ast.AsyncWith)) and _is_one_of(node, parent.body):
        for item in parent.items:
            yield from _names_in_target(item.optional_vars)
    is_element = isinstance(
        parent, (*_COMPREHENSIONS_THAT_RUN_AT_ONCE, ast.GeneratorExp)
    ) and not isinstance(node, ast.comprehension)
    if is_element:
        for generator in parent.generators:
            yield from _names_in_target(generator.target)


def _is_one_of(node: ast.AST, nodes: Iterable[ast.AST]) -> bool:
    return any(other is node for other in nodes)


def _index_of(items: Iterable[ast.AST | None], wanted: ast.AST) -> int:
    return next(index for index, item in enumerate(items) if item is wanted)


def _bound_by_statement(statement: ast.AST) -> Iterator[ast.AST]:
    if isinstance(statement, ast.Assign):
        for target in statement.targets:
            yield from _names_in_target(target)
    elif isinstance(statement, ast.AnnAssign):
        if statement.value is not None:
            yield from _names_in_target(statement.target)
    elif isinstance(statement, (ast.Import, ast.ImportFrom)):
        yield from statement.names
    elif isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        yield statement


def _names_in_target(target: ast.expr | None) -> Iterator[ast.AST]:
    if isinstance(target, ast.Name):
        yield target
    elif isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            yield from _names_in_target(element)
    elif isinstance(target, ast.Starred):
        yield from _names_in_target(target.value)
