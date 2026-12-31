"""Whether the program visibly gives a class, or an object of it, to code outside the workspace.

A library can look for any attribute on an object that it gets, as `csv.writer` looks for `delimiter` on a dialect, so a
member of such a class cannot be renamed or moved, unless the call is known to look up no such name (see
names_looked_up.py). This follows the objects forward: through variables, parameters, return values, attributes, and
containers, in all files. It stops at what is no longer such an object, such as `order.total`.
An attribute is followed by its name alone, on any object.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Callable, Iterator
from typing import Union

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.closed_classes import symbol_of_class
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_looked_up import (
    BASE_CLASSES_THAT_LOOK_UP_NOTHING_ON_THEIR_ATTRIBUTES,
    CLASS_METHODS_OF_BUILTINS_THAT_MAKE_A_CONTAINER,
    METHODS_LOGGING_AN_ARGUMENT,
    METHODS_OF_CONTAINERS,
    METHODS_READING_A_CONTAINER,
    call_may_look_up,
    method_may_look_up,
)
from riktigrefactor.names_of_standard_bases import may_be_used_by_standard_base
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.standard_object import builtin_class
from riktigrefactor.uses_of_paths import SuspectPaths, Use
from riktigrefactor.workspace import SourceFile

_Function = Union[ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda]
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_DISPLAY_NODES = (
    ast.Tuple,
    ast.List,
    ast.Set,
    ast.Dict,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)
_NODES_WITH_THE_VALUE_OF_A_PART = (
    *_DISPLAY_NODES,
    ast.Starred,
    ast.BoolOp,
    newer_syntax.NamedExpr,
    ast.Await,
)
_FIXTURE = SuspectPaths("pytest.fixture", "pytest_asyncio.fixture")
_READ_ROLES = {OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ}
_BUILTINS_GIVING_BACK_AN_ARGUMENT_OR_ITS_ITEMS = {
    "dict", "enumerate", "filter", "frozenset", "getattr", "iter", "list", "map", "max", "min", "next", "reversed", "set",
    "sorted", "tuple", "zip",
}  # fmt: skip
_BUILTINS_CALLING_AN_ARGUMENT = {"filter", "map", "max", "min", "sorted"}
_MODULES_CALLING_AN_ARGUMENT = {"functools", "itertools"}
_CALLS_MAKING_ATTRIBUTES_OF_THEIR_KEYWORDS = {
    "types.SimpleNamespace",
    "copy.replace",
    "dataclasses.replace",
}


def where_given_to_a_library(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    names: set[str],
) -> tuple[str, Location] | None:
    """What gets the class or an object of it and may look up one of the names on it, and where; None when the program does
    not visibly do that.
    """
    return _Search(context, names).run(file, class_node)


def finder_of_functions_called(
    context: AnalyzedWorkspace,
) -> Callable[
    [SourceFile, ast.expr], list[tuple[SourceFile, _Function | ast.ClassDef] | None]
]:
    """For a callee, the functions and classes of the workspace that it can be, with None for anything else."""
    search = _Search(context, set())
    return lambda file, callee: list(search.functions_called(file, callee, set()))


class _Found(Exception):
    def __init__(self, what: str, location: Location) -> None:
        super().__init__(what)
        self.what = what
        self.location = location


class _Search:
    def __init__(self, context: AnalyzedWorkspace, names: set[str]) -> None:
        self.context = context
        self.names = names
        self.bindings = context.bindings
        self.followed: set[object] = set()
        self.known_not_to_be_outside: set[int] = set()
        """The `id` of each expression."""
        self.pending: list[tuple[SourceFile, ast.AST]] = []
        self.reads_of: dict[Symbol, list[Occurrence]] = defaultdict(list)
        self.bindings_of_attribute: dict[str, list[Occurrence]] = defaultdict(list)
        self.methods: dict[str, list[tuple[SourceFile, _Function]]] = defaultdict(list)
        for occurrence in context.bindings.occurrences:
            if occurrence.role in _READ_ROLES:
                symbols = (occurrence.symbol, *occurrence.alternatives)
                for symbol in {
                    origin
                    for read in symbols
                    for origin in (read, *context.bindings.possible_origins_of(read))
                }:
                    self.reads_of[symbol].append(occurrence)
            elif occurrence.role is OccurrenceRole.ATTRIBUTE_WRITE or _is_in_class(
                occurrence.symbol
            ):
                self.bindings_of_attribute[occurrence.symbol.name].append(occurrence)
                if isinstance(occurrence.node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.methods[occurrence.symbol.name].append(
                        (context.file(occurrence.file), occurrence.node)
                    )

    def run(
        self, file: SourceFile, class_node: ast.ClassDef
    ) -> tuple[str, Location] | None:
        try:
            self.follow_class(file, class_node)
            while self.pending:
                self.follow_use(*self.pending.pop())
        except _Found as found:
            return found.what, found.location
        return None

    # ---- what holds the objects ----

    def follow(self, file: SourceFile, node: ast.AST) -> None:
        if id(node) not in self.followed:
            self.followed.add(id(node))
            self.pending.append((file, node))

    def follow_symbol(self, symbol: Symbol) -> None:
        for origin in (symbol, *self.bindings.possible_origins_of(symbol)):
            if _is_in_class(origin):
                self.follow_attribute(origin.name)
            if origin not in self.followed:
                self.followed.add(origin)
                for occurrence in self.reads_of[origin]:
                    self.follow(self.context.file(occurrence.file), occurrence.node)

    def follow_attribute(self, name: str) -> None:
        self.follow_symbol(Symbol(SymbolKind.ATTRIBUTE, "", (), name))

    def follow_class(self, file: SourceFile, class_node: ast.ClassDef) -> None:
        if class_node in self.followed:
            return
        self.followed.add(class_node)
        self.follow_symbol(symbol_of_class(self.context, file, class_node))
        for statement in class_node.body:
            if isinstance(
                statement, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) and not self.is_static(file, statement):
                parameters = [*statement.args.posonlyargs, *statement.args.args]
                if parameters:
                    self.follow_symbol(self.symbol_bound_by(file, parameters[0]))

    def is_static(
        self, file: SourceFile, function: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        return any(
            origin_of_expression(self.context, file, decorator)
            == Symbol(SymbolKind.BUILTIN, "", (), "staticmethod")
            for decorator in function.decorator_list
        )

    def may_make_fixtures(
        self, function: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        """`@pytest.fixture`, also with options; `order = pytest.fixture(order)` may make one of any function."""
        decorators = [
            decorator.func if isinstance(decorator, ast.Call) else decorator
            for decorator in function.decorator_list
        ]
        if any(
            "fixture" in name
            for decorator in decorators
            for name in syntax_trees.spelled_in(decorator)
        ):
            return True
        return any(
            any(use.node is decorator for decorator in decorators)
            or not self.is_a_decorator(use)
            for use in self.bindings.meanings.uses_of(_FIXTURE)
        )

    def is_a_decorator(self, use: Use) -> bool:
        node: ast.AST | None = use.node
        if use.call is not None:
            node = use.call
        decorated = self.context.parents.of(use.file, node)
        return isinstance(decorated, (ast.FunctionDef, ast.AsyncFunctionDef))

    def symbol_bound_by(self, file: SourceFile, node: ast.AST) -> Symbol:
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(node)
        return next(o.symbol for o in occurrences if o.role not in _READ_ROLES)

    def follow_results(self, file: SourceFile, node: ast.AST) -> None:
        """The function that holds the `return` or `yield` gives back such an object."""
        function = self.context.parents.existing_parent_of(file, node)
        while not isinstance(function, (*_FUNCTION_NODES, ast.ClassDef, ast.Module)):
            function = self.context.parents.existing_parent_of(file, function)
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if isinstance(function, ast.Lambda):
                self.follow(file, function)
            return
        for decorator in function.decorator_list:
            if self.is_outside(file, decorator):
                raise self.found(
                    file,
                    function,
                    f"{file.text_of(decorator)}, which decorates a function that returns it,",
                )
        self.follow_symbol(self.symbol_bound_by(file, function))
        if self.may_make_fixtures(function):
            for occurrence in self.bindings.occurrences:
                if (
                    occurrence.role is OccurrenceRole.PARAMETER
                    and occurrence.symbol.name == function.name
                ):
                    self.follow_symbol(occurrence.symbol)

    def found(self, file: SourceFile, node: ast.AST, what: str) -> _Found:
        return _Found(what, file.location_of_node(node))

    # ---- one use ----

    def follow_use(self, file: SourceFile, node: ast.AST) -> None:
        parent = self.context.parents.of(file, node)
        if isinstance(parent, ast.Call):
            if parent.func is node:
                self.follow(file, parent)
            else:
                self.follow_argument(file, parent, node)
        elif isinstance(parent, ast.keyword):
            holder = self.context.parents.of(file, parent)
            if isinstance(holder, ast.Call):
                self.follow_argument(file, holder, parent)
            elif isinstance(holder, ast.ClassDef) and any(
                self.is_base_that_may_look_up(file, base) for base in holder.bases
            ):
                raise self.found(file, parent, f"the class statement of {holder.name}")
        elif isinstance(parent, ast.Attribute):
            call = self.context.parents.of(file, parent)
            if (
                parent.attr in METHODS_READING_A_CONTAINER
                and isinstance(call, ast.Call)
                and call.func is parent
            ):
                self.follow(file, call)
        elif isinstance(parent, _NODES_WITH_THE_VALUE_OF_A_PART):
            if isinstance(parent, newer_syntax.NamedExpr):
                self.follow_store(file, parent.target)
            self.follow(file, parent)
        elif isinstance(parent, (ast.IfExp, ast.Subscript)):
            if node is not (
                parent.test if isinstance(parent, ast.IfExp) else parent.slice
            ):
                self.follow(file, parent)
        elif isinstance(parent, ast.BinOp):
            if isinstance(node, _DISPLAY_NODES):
                self.follow(file, parent)
        elif isinstance(parent, ast.Lambda):
            self.follow(file, parent)
        elif isinstance(parent, ast.arguments):
            function = self.context.parents.of(file, parent)
            assert isinstance(function, _FUNCTION_NODES)
            for parameter in _parameters(function):
                self.follow_symbol(self.symbol_bound_by(file, parameter))
        elif isinstance(parent, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            if parent.value is node:
                for target in (
                    parent.targets
                    if isinstance(parent, ast.Assign)
                    else [parent.target]
                ):
                    self.follow_store(file, target)
        elif isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
            if parent.iter is node:
                self.follow_store(file, parent.target)
        elif isinstance(parent, ast.withitem):
            if parent.optional_vars is not None:
                self.follow_store(file, parent.optional_vars)
        elif isinstance(parent, (ast.Return, ast.Yield, ast.YieldFrom)):
            self.follow_results(file, parent)
        elif isinstance(parent, newer_syntax.Match):
            for case in parent.cases:
                for pattern in ast.walk(case.pattern):
                    if isinstance(
                        pattern, newer_syntax.MatchClass
                    ) and self.is_of_another_package(file, pattern.cls):
                        raise self.found(
                            file,
                            pattern,
                            f"{file.text_of(pattern.cls)}, which may look at the members of the object,",
                        )
                    for occurrence in self.bindings.module_of_file(
                        file.path
                    ).occurrences_of_node(pattern):
                        if occurrence.role is OccurrenceRole.MATCH_CAPTURE:
                            self.follow_symbol(occurrence.symbol)
        elif isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node in parent.decorator_list:
                self.follow_symbol(self.symbol_bound_by(file, parent))
        elif isinstance(parent, ast.ClassDef) and node in parent.bases:
            if any(self.is_base_that_may_look_up(file, base) for base in parent.bases):
                raise self.found(file, node, f"the other base class of {parent.name}")
            self.follow_class(file, parent)

    def follow_store(self, file: SourceFile, target: ast.expr) -> None:
        if isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                self.follow_store(file, element)
        elif isinstance(target, ast.Starred):
            self.follow_store(file, target.value)
        elif isinstance(target, ast.Name):
            symbol = self.symbol_bound_by(file, target)
            if _is_in_class(symbol):
                self.check_class_is_not_used_by_a_library(
                    file, self.class_around(file, target), target
                )
            self.follow_symbol(symbol)
        elif isinstance(target, ast.Attribute):
            if self.is_outside(file, target.value):
                raise self.found(
                    file,
                    target,
                    f"{file.text_of(target.value)}, which is not from the workspace,",
                )
            if isinstance(target.value, ast.Name) and target.value.id == "self":
                self.check_class_is_not_used_by_a_library(
                    file, self.class_around(file, target), target
                )
            for occurrence in self.bindings.module_of_file(
                file.path
            ).occurrences_of_node(target):
                self.follow_symbol(occurrence.symbol)
        elif isinstance(target, ast.Subscript):
            self.follow_container(file, target.value)

    def follow_container(self, file: SourceFile, container: ast.expr) -> None:
        """The object is put into the container, which an expression reads."""
        if self.is_outside(file, container):
            raise self.found(
                file,
                container,
                f"{file.text_of(container)}, which is not from the workspace,",
            )
        while isinstance(container, (ast.Subscript, ast.Call)):
            container = (
                container.value
                if isinstance(container, ast.Subscript)
                else container.func
            )
            if isinstance(container, ast.Attribute):
                container = container.value
        for occurrence in self.bindings.module_of_file(file.path).occurrences_of_node(
            container
        ):
            self.follow_symbol(occurrence.symbol)

    def class_around(
        self, file: SourceFile, node: ast.AST | None
    ) -> ast.ClassDef | None:
        while node is not None and not isinstance(node, ast.ClassDef):
            node = self.context.parents.of(file, node)
        return node

    def check_class_is_not_used_by_a_library(
        self, file: SourceFile, holder: ast.ClassDef | None, target: ast.expr
    ) -> None:
        """A base class or decorator from outside reads attributes of the class by name, such as a formatter."""
        if holder is None:
            return
        for node in [*holder.bases, *holder.decorator_list]:
            origin = origin_of_expression(self.context, file, node)
            if origin is not None and origin.kind is SymbolKind.EXTERNAL:
                if (
                    _path_of(origin)
                    in BASE_CLASSES_THAT_LOOK_UP_NOTHING_ON_THEIR_ATTRIBUTES
                ):
                    continue
            if not self.is_outside(file, node):
                continue
            raise self.found(
                file,
                target,
                f"the base class or decorator of {holder.name}, as an attribute,",
            )

    # ---- calls ----

    def follow_argument(
        self, file: SourceFile, call: ast.Call, argument: ast.AST
    ) -> None:
        callee = call.func
        origin = origin_of_expression(self.context, file, callee)
        others = [
            a
            for a in [*call.args, *(k.value for k in call.keywords)]
            if a is not argument
        ]
        if origin is not None and origin.kind is SymbolKind.BUILTIN:
            calls_an_argument = origin.name in _BUILTINS_CALLING_AN_ARGUMENT
            if origin.name == "setattr" and argument is call.args[-1]:
                self.follow_container(file, call.args[0])
                if isinstance(call.args[1], ast.Constant):
                    self.follow_attribute(str(call.args[1].value))
            if origin.name in ("isinstance", "issubclass") and any(
                self.is_of_another_package(file, n) for n in ast.walk(call.args[-1])
            ):
                raise self.found(
                    file,
                    call,
                    f"{file.text_of(call.args[-1])}, which may look at the members of the object,",
                )
            if origin.name in _BUILTINS_GIVING_BACK_AN_ARGUMENT_OR_ITS_ITEMS:
                self.follow(file, call)
        elif (
            origin is not None
            and origin.kind is SymbolKind.EXTERNAL
            and not call_may_look_up(_path_of(origin), self.names)
        ):
            calls_an_argument = origin.module in _MODULES_CALLING_AN_ARGUMENT
            self.follow(file, call)
            if (
                _path_of(origin) in _CALLS_MAKING_ATTRIBUTES_OF_THEIR_KEYWORDS
                and isinstance(argument, ast.keyword)
                and argument.arg
            ):
                self.follow_attribute(argument.arg)
        elif self.makes_a_builtin_container(file, callee):
            self.follow(file, call)
            return
        else:
            functions = list(self.functions_called(file, callee, set()))
            if isinstance(callee, ast.Attribute) and self.is_method_of_a_library(
                file, callee
            ):
                functions = [None]
            if (
                functions == [None]
                and isinstance(callee, ast.Attribute)
                and self.is_taken_by_a_method(file, call, callee)
            ):
                return
            for function in functions:
                if function is None:
                    raise self.found(
                        file,
                        call,
                        f"{file.text_of(callee)}, which may not be from the workspace,",
                    )
                self.follow_into(*function, call, argument)
            return
        if calls_an_argument and any(self.is_outside(file, other) for other in others):
            raise self.found(
                file,
                call,
                f"a function that {file.text_of(callee)} calls, which is not from the workspace,",
            )

    def makes_a_builtin_container(self, file: SourceFile, callee: ast.expr) -> bool:
        if not isinstance(callee, ast.Attribute):
            return False
        owner = origin_of_expression(self.context, file, callee.value)
        return (
            owner is not None
            and owner.kind is SymbolKind.BUILTIN
            and (owner.name, callee.attr)
            in CLASS_METHODS_OF_BUILTINS_THAT_MAKE_A_CONTAINER
        )

    def is_of_another_package(self, file: SourceFile, node: ast.AST) -> bool:
        """Not of the standard library, whose types that look for members are known (see names_checked_by_types.py)."""
        origin = (
            origin_of_expression(self.context, file, node)
            if isinstance(node, (ast.Name, ast.Attribute))
            else None
        )
        return (
            origin is not None
            and origin.kind is SymbolKind.EXTERNAL
            and origin.module.partition(".")[0] not in STANDARD_LIBRARY_MODULES
        )

    def is_method_of_a_library(self, file: SourceFile, callee: ast.Attribute) -> bool:
        if isinstance(callee.value, ast.Call) and _is_super(callee.value.func):
            return self.has_outside_base(file, self.class_around(file, callee))
        return self.is_outside(file, callee.value)

    def is_taken_by_a_method(
        self, file: SourceFile, call: ast.Call, callee: ast.Attribute
    ) -> bool:
        """Whether the method is, by its name and its receiver, one of a container, a logger, or a test."""
        receiver = callee.value
        if method_may_look_up(callee.attr, self.names):
            return False
        if isinstance(receiver, ast.Call) and _is_super(receiver.func):
            return not self.is_method_of_a_library(file, callee)
        if self.is_outside(file, receiver):
            return callee.attr in METHODS_LOGGING_AN_ARGUMENT and any(
                "log" in name.lower() for name in syntax_trees.spelled_in(receiver)
            )
        if self.is_compiled_pattern(file, receiver):
            return True
        if callee.attr in METHODS_OF_CONTAINERS:
            self.follow_container(file, receiver)
            self.follow(file, call)
            return True
        return (
            callee.attr in METHODS_LOGGING_AN_ARGUMENT
            or callee.attr.startswith(("assert", "subTest"))
            or _is_plain(receiver)
        )

    def is_compiled_pattern(self, file: SourceFile, receiver: ast.expr) -> bool:
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(
            receiver
        )
        bound = [
            b for o in occurrences for b in self.bindings.bindings_that_may_give(o)
        ]
        values = [
            value
            for b in bound
            for value in self.values_of_binding(self.context.file(b.file), b)
        ]
        return bool(values) and all(
            isinstance(v, ast.Call) and self.is_re_compile(f, v.func) for f, v in values
        )

    def is_re_compile(self, file: SourceFile, node: ast.expr) -> bool:
        origin = origin_of_expression(self.context, file, node)
        return origin is not None and _path_of(origin) == "re.compile"

    def has_outside_base(
        self, file: SourceFile, class_node: ast.ClassDef | None
    ) -> bool:
        return class_node is not None and any(
            self.is_base_that_may_look_up(file, base) for base in class_node.bases
        )

    def is_base_that_may_look_up(self, file: SourceFile, base: ast.expr) -> bool:
        """Whether the base class is from outside and may look up one of the names on `self`.

        A class of Python looks up the names that names_of_standard_bases.py derives for it, also a builtin one such as
        `dict` or `SystemExit`, and any name when it is not in that table. What a call of the class looks up on its
        arguments, which `is_outside` asks, says nothing about that.
        """
        origin = origin_of_expression(self.context, file, base)
        standard = None if origin is None else standard_object(self.context, origin)
        if standard is None or not self.names:
            return self.is_outside(file, base)
        if standard == builtin_class("object"):
            return False
        target = self.context.workspace.target
        return any(
            may_be_used_by_standard_base(target, standard, name) for name in self.names
        )

    def follow_into(
        self,
        file: SourceFile,
        function: _Function | ast.ClassDef,
        call: ast.Call,
        argument: ast.AST,
    ) -> None:
        """The parameters that can get the argument; an attribute for each field of a class without `__init__`."""
        if isinstance(function, ast.ClassDef):
            constructors = [
                s
                for s in function.body
                if isinstance(s, ast.FunctionDef) and s.name in ("__init__", "__new__")
            ]
            for constructor in constructors:
                self.follow_into(file, constructor, call, argument)
            if not constructors:
                if self.has_outside_base(file, function) or any(
                    self.is_outside(file, d) for d in function.decorator_list
                ):
                    raise self.found(
                        file, function, f"{function.name}, which a library constructs,"
                    )
                for statement in function.body:
                    if isinstance(statement, ast.AnnAssign) and isinstance(
                        statement.target, ast.Name
                    ):
                        self.follow_attribute(statement.target.id)
                for base in function.bases:
                    for found in self.functions_called(file, base, set()):
                        if found is not None:
                            self.follow_into(*found, call, argument)
            return
        if not isinstance(function, ast.Lambda):
            for decorator in function.decorator_list:
                if self.is_outside(file, decorator):
                    raise self.found(
                        file,
                        function,
                        f"{file.text_of(decorator)}, which decorates the function that gets it,",
                    )
        for parameter in parameters_that_may_get(function, call, argument):
            self.follow_symbol(self.symbol_bound_by(file, parameter))

    def functions_called(
        self, file: SourceFile, callee: ast.expr, seen: set[int]
    ) -> Iterator[tuple[SourceFile, _Function | ast.ClassDef] | None]:
        """The functions and classes of the workspace that the expression can be, with None for anything else."""
        if id(callee) in seen:
            return
        seen.add(id(callee))
        if isinstance(callee, ast.Lambda):
            yield file, callee
            return
        if isinstance(
            callee,
            (ast.IfExp, ast.BoolOp, ast.List, ast.Tuple, ast.Dict, ast.Subscript),
        ):
            for part in _parts(callee):
                yield from self.functions_called(file, part, seen)
            return
        origin = origin_of_expression(self.context, file, callee)
        if (
            origin is not None
            and origin.kind is SymbolKind.UNRESOLVED_NAME
            and origin.module in self.bindings.modules
        ):
            star_imported: list[tuple[SourceFile, _Function | ast.ClassDef] | None]
            star_imported = list(
                definitions_at_the_top_of_any_module(self.context, origin.name)
            )
            yield from star_imported or [None]
            return
        if origin is None or origin.kind in (
            SymbolKind.EXTERNAL,
            SymbolKind.UNRESOLVED_NAME,
            SymbolKind.MODULE,
        ):
            yield None
            return
        if origin.kind is SymbolKind.BUILTIN:
            return  # a builtin that is called through another name
        if origin.kind is SymbolKind.ATTRIBUTE or _is_in_class(origin):
            bound = self.bindings_of_attribute[origin.name]
        else:
            bound = self.bindings.binding_occurrences_of(origin)
        if not bound:
            yield None
        for binding in bound:
            binding_file = self.context.file(binding.file)
            if isinstance(
                binding.node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                yield binding_file, binding.node
                continue
            values = self.values_of_binding(binding_file, binding)
            if not values:
                yield None
            for value_file, value in values:
                yield from self.functions_called(value_file, value, seen)

    def values_of_binding(
        self, file: SourceFile, binding: Occurrence
    ) -> list[tuple[SourceFile, ast.expr]]:
        """What the binding assigns; for a parameter, what the calls of its function pass."""
        parent = self.context.parents.of(file, binding.node)
        if (
            isinstance(parent, (ast.Assign, ast.AnnAssign, newer_syntax.NamedExpr))
            and parent.value is not None
        ):
            return [(file, parent.value)]
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
            return [(file, parent.iter)]
        if isinstance(parent, ast.withitem):
            return [(file, parent.context_expr)]
        if binding.role is not OccurrenceRole.PARAMETER or not isinstance(
            binding.scope.node, (ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            return []
        function = binding.scope.node
        symbol = self.symbol_bound_by(file, function)
        callables = [symbol]
        if _is_in_class(symbol):
            callables = [Symbol(SymbolKind.ATTRIBUTE, "", (), symbol.name)]
            class_node = self.context.parents.of(file, function)
            if symbol.name == "__init__" and isinstance(class_node, ast.ClassDef):
                callables = [symbol_of_class(self.context, file, class_node)]
        values: list[tuple[SourceFile, ast.expr]] = []
        for use in [use for symbol in callables for use in self.reads_of[symbol]]:
            use_file = self.context.file(use.file)
            call = self.context.parents.of(use_file, use.node)
            if not isinstance(call, ast.Call) or call.func is not use.node:
                continue
            arguments: list[ast.expr | ast.keyword] = [*call.args, *call.keywords]
            for argument in arguments:
                if binding.node in parameters_that_may_get(function, call, argument):
                    values.append(
                        (
                            use_file,
                            argument.value
                            if isinstance(argument, ast.keyword)
                            else argument,
                        )
                    )
        defaults = _defaults(function).get(id(binding.node))
        return [*values, *([(file, defaults)] if defaults is not None else [])]

    # ---- objects from outside ----

    def is_outside(self, file: SourceFile, node: ast.expr) -> bool:
        """Whether the expression is visibly an object, function, or class of a library: `csv`, `logging.getLogger(x)`,
        or a variable or attribute that is assigned one.
        """
        seen: set[int] = set()
        pending = [(file, node)]
        while pending:
            file, node = pending.pop()
            if id(node) in seen or id(node) in self.known_not_to_be_outside:
                continue
            seen.add(id(node))
            origin = self.origin_when_visible(file, node)
            if origin is not None and origin.kind is SymbolKind.EXTERNAL:
                if not _takes_any_object(origin):
                    return True
                continue
            pending.extend(self.expressions_giving_the_value(file, node, origin))
        self.known_not_to_be_outside |= seen
        return False

    def origin_when_visible(self, file: SourceFile, node: ast.expr) -> Symbol | None:
        """Of the expression, or of what it calls."""
        return origin_of_expression(
            self.context, file, node.func if isinstance(node, ast.Call) else node
        )

    def expressions_giving_the_value(
        self, file: SourceFile, node: ast.expr, origin: Symbol | None
    ) -> Iterator[tuple[SourceFile, ast.expr]]:
        """The expressions that the value of this one may come from; when one is from a library, so is this one."""
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                yield file, node.func.value
            for found in self.functions_called(file, node.func, set()):
                if found is None or not isinstance(
                    found[1], (ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    continue
                for returned in ast.walk(found[1]):
                    if isinstance(returned, ast.Return) and returned.value is not None:
                        yield found[0], returned.value
            return
        if isinstance(
            node,
            (
                ast.IfExp,
                ast.BoolOp,
                ast.Await,
                ast.Starred,
                newer_syntax.NamedExpr,
                ast.Subscript,
            ),
        ):
            for part in _parts(node):
                yield file, part
            return
        if origin is None or origin.kind is SymbolKind.BUILTIN:
            return
        if origin.kind is SymbolKind.ATTRIBUTE:
            yield file, node.value
        bound = (
            self.bindings_of_attribute[origin.name]
            if origin.kind is SymbolKind.ATTRIBUTE or _is_in_class(origin)
            else self.bindings.binding_occurrences_of(origin)
        )
        for binding in bound:
            yield from self.values_of_binding(self.context.file(binding.file), binding)


def definitions_at_the_top_of_any_module(
    context: AnalyzedWorkspace, name: str
) -> Iterator[tuple[SourceFile, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]]:
    """What a star import of a workspace module may give, when nothing else binds the name."""
    for file in context.workspace.files.values():
        for statement in file.tree.body:
            if (
                isinstance(
                    statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                )
                and statement.name == name
            ):
                yield file, statement


def _is_in_class(symbol: Symbol) -> bool:
    return (
        symbol.kind is SymbolKind.BINDING
        and bool(symbol.scope)
        and symbol.scope[-1].kind is ScopeKind.CLASS
    )


def _path_of(origin: Symbol) -> str:
    return f"{origin.module}.{origin.name}" if origin.name else origin.module


def _takes_any_object(origin: Symbol) -> bool:
    return not call_may_look_up(_path_of(origin), ())


def _is_plain(node: ast.expr) -> bool:
    return isinstance(node, (ast.Constant, ast.JoinedStr, *_DISPLAY_NODES))


def _is_super(node: ast.expr) -> bool:
    return isinstance(node, ast.Name) and node.id == "super"


def _parts(node: ast.expr) -> list[ast.expr]:
    """The expressions whose value the node can have, or hold."""
    if isinstance(node, ast.IfExp):
        return [node.body, node.orelse]
    if isinstance(node, (ast.BoolOp, ast.Dict)):
        return node.values
    if isinstance(node, (ast.List, ast.Tuple)):
        return node.elts
    return [node.value]


def _parameters(function: _Function) -> list[ast.arg]:
    arguments = function.args
    every = [
        *arguments.posonlyargs,
        *arguments.args,
        arguments.vararg,
        *arguments.kwonlyargs,
        arguments.kwarg,
    ]
    return [parameter for parameter in every if parameter is not None]


def _defaults(function: _Function) -> dict[int, ast.expr]:
    arguments = function.args
    positional = [*arguments.posonlyargs, *arguments.args]
    found = {
        id(p): d for p, d in zip(reversed(positional), reversed(arguments.defaults))
    }
    return {
        **found,
        **{
            id(p): d
            for p, d in zip(arguments.kwonlyargs, arguments.kw_defaults)
            if d is not None
        },
    }


def parameters_that_may_get(
    function: _Function, call: ast.Call, argument: ast.AST
) -> list[ast.arg]:
    """The parameters of the function that the argument of the call can reach, also when the call passes a receiver."""
    arguments = function.args
    if isinstance(argument, ast.keyword):
        if argument.arg is None:
            return _parameters(function)
        named = [
            p for p in [*arguments.args, *arguments.kwonlyargs] if p.arg == argument.arg
        ]
        return named or ([arguments.kwarg] if arguments.kwarg else [])
    index = call.args.index(argument)
    if any(isinstance(a, ast.Starred) for a in call.args[: index + 1]):
        return _parameters(function)
    positional = [*arguments.posonlyargs, *arguments.args]
    has_receiver = bool(positional) and positional[0].arg in ("self", "cls")
    index += 1 if has_receiver else 0
    if index < len(positional):
        return [positional[index]]
    return [arguments.vararg] if arguments.vararg else []
