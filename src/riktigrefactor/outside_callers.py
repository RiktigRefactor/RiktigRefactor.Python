"""Whether code outside the workspace may call a function or method of it, and so may pass its parameters by keyword.

A library calls with the keywords of its own signature: `argparse` calls `formatter_class(prog=...)`, and makes an action
with `action(option_strings=..., dest=...)`. So a parameter cannot be renamed when such code may call the function:

- a method of a class whose base class, from outside the workspace, has an attribute of that name, through the whole order
  of its base classes, including `object` and `type`; that covers `__init__`, `__new__` and the special methods;
- a function or class that the program visibly gives to code outside the workspace: as an argument, as a decorator, or by
  assigning it to an attribute of a library, also through variables and parameters of the workspace;
- a method that Python calls with the keywords of a class creation, when the workspace creates a class with keywords in a
  way other than a class statement, such as `type("C", (Base,), {}, flag=1)` or `types.new_class`;
- a method that `copy` and `pickle` call with keywords from a dict that the program builds, such as `__new__` for
  `__getnewargs_ex__`, and `__replace__` for `copy.replace`.
"""

from __future__ import annotations

import ast
import copy
import copyreg
import inspect
import types
from typing import Union

from riktigrefactor import newer_syntax
from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_looked_up import METHODS_PUTTING_AN_ARGUMENT_INTO_A_CONTAINER
from riktigrefactor.objects_given_to_libraries import (
    finder_of_functions_called,
    parameters_that_may_get,
)
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import OccurrenceRole, Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile

_Function = Union[ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda]
_CONSTRUCTORS = ("__init__", "__new__")
_NODES_WITH_THE_VALUE_OF_A_PART = (
    ast.Tuple, ast.List, ast.Set, ast.Dict, ast.Starred, ast.BoolOp, ast.IfExp, newer_syntax.NamedExpr, ast.Await,
)  # fmt: skip
STANDARD_DECORATORS_THAT_ADD_NO_CALLER = {
    "abc.abstractmethod", "contextlib.asynccontextmanager", "contextlib.contextmanager", "dataclasses.dataclass",
    "functools.cache", "functools.cached_property", "functools.lru_cache", "functools.singledispatch",
    "functools.singledispatchmethod", "functools.total_ordering", "functools.wraps", "typing.final", "typing.overload",
    "typing.override", "typing.no_type_check",
}  # fmt: skip
"""They give back the function, or a wrapper that calls it with the arguments of the calls of the program."""
_METHODS_OF_PROPERTY = ("getter", "setter", "deleter")
METHODS_GETTING_THE_KEYWORDS_OF_A_CLASS_CREATION = {"__init_subclass__"}
"""Of the base classes; a metaclass's `__new__`, `__init__` and `__prepare__` are those of `type`, which is from outside."""
FUNCTIONS_CREATING_A_CLASS_WITH_KEYWORDS = {
    f"types.{name}"
    for name, function in vars(types).items()
    if inspect.isfunction(function) and "kwds" in inspect.signature(function).parameters
}
"""Such as `types.new_class(name, bases, kwds)`, derived from their signatures."""
METHODS_GIVING_KEYWORDS_FOR_NEW = {"__getnewargs_ex__", "__reduce__", "__reduce_ex__"}
"""`copy` and `pickle` call `cls.__new__(cls, *args, **kwargs)` with what they give (see tests/test_outside_callers.py)."""
NAMES_GIVING_KEYWORDS_FOR_NEW = {
    name
    for name in vars(copyreg)
    if name.endswith("_ex__") and callable(getattr(copyreg, name))
}
"""`copyreg.__newobj_ex__`, which `__reduce__` can give with any class and keywords."""
METHODS_CALLED_WITH_THE_KEYWORDS_OF_THEIR_CALLER = (
    {"__replace__"} if hasattr(copy, "replace") else set()
)
"""`copy.replace(obj, x=1)` calls `obj.__replace__(x=1)`."""


def why_outside_code_may_call(
    context: AnalyzedWorkspace, file: SourceFile, function: _Function
) -> tuple[str, Location] | None:
    """What outside the workspace may call the function, and where the program lets it; None when nothing visibly does."""
    class_node = context.parents.of(file, function)
    if isinstance(function, ast.Lambda) or not isinstance(class_node, ast.ClassDef):
        class_node = None
    if class_node is not None:
        base = _base_from_outside_with(context, file, class_node, function.name, set())
        if base is not None:
            return (
                f"{base}, a base class of {class_node.name} from outside the workspace, has {function.name}",
                file.location_of_node(class_node),
            )
        found = _protocol_calling_with_keywords(
            context, function.name, file.location_of_node(function)
        )
        if found is not None:
            return found
    search = _Search(context)
    if not isinstance(function, ast.Lambda):
        search.check_decorators(file, function)
    if class_node is None:
        search.follow_value(file, function)
    else:
        search.follow_attribute(function.name)
        if function.name in _CONSTRUCTORS:
            search.check_decorators(file, class_node)
            search.follow_value(file, class_node)
    return search.found


def _protocol_calling_with_keywords(
    context: AnalyzedWorkspace, method: str, where: Location
) -> tuple[str, Location] | None:
    """What of Python may call the method with keywords that the program spells elsewhere; anything not followed counts."""
    if method in METHODS_CALLED_WITH_THE_KEYWORDS_OF_THEIR_CALLER:
        return f"copy.replace calls {method} with the keywords of its caller", where
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if (
                method in METHODS_GETTING_THE_KEYWORDS_OF_A_CLASS_CREATION
                and isinstance(node, ast.Call)
            ):
                if _creates_a_class_with_keywords(context, file, node):
                    return (
                        f"{file.text_of(node)} creates a class with keywords, which go to {method}",
                        file.location_of_node(node),
                    )
            if method == "__new__":
                if (
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name in METHODS_GIVING_KEYWORDS_FOR_NEW
                ):
                    return (
                        f"{node.name} may give keywords that copy and pickle pass to __new__",
                        file.location_of_node(node),
                    )
                spelled = getattr(
                    node, "id", getattr(node, "attr", getattr(node, "value", None))
                )
                if (
                    isinstance(spelled, str)
                    and spelled in NAMES_GIVING_KEYWORDS_FOR_NEW
                ):
                    return (
                        f"{spelled} passes keywords to __new__",
                        file.location_of_node(node),
                    )
    return None


def _creates_a_class_with_keywords(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call
) -> bool:
    """`type(name, bases, namespace, **keywords)`, a function that takes such keywords as a dict, or a call of a class of
    the workspace that may be a metaclass; a callee that is not resolved has its keywords checked as any call's are.
    """
    origin = origin_of_expression(context, file, call.func)
    if origin is None:
        return False
    if origin == Symbol(SymbolKind.BUILTIN, "", (), "type"):
        return bool(call.keywords)
    if origin.kind is SymbolKind.EXTERNAL:
        return (
            f"{origin.module}.{origin.name}" in FUNCTIONS_CREATING_A_CLASS_WITH_KEYWORDS
            and (
                len(call.args) > 2
                or any(k.arg in ("kwds", None) for k in call.keywords)
                or any(isinstance(a, ast.Starred) for a in call.args)
            )
        )
    definition = _class_of_the_workspace(context, origin)
    if definition is None or not (call.keywords or len(call.args) > 1):
        return False
    return (
        _base_from_outside_with(context, *definition, "__prepare__", set()) is not None
    )


def _base_from_outside_with(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    name: str,
    seen: set[int],
) -> str | None:
    """The base class from outside the workspace that has the attribute, or that cannot be looked into."""
    if id(class_node) in seen:
        return None
    seen.add(id(class_node))
    for base in class_node.bases:
        node = base.value if isinstance(base, ast.Subscript) else base
        origin = origin_of_expression(context, file, node)
        if origin == Symbol(SymbolKind.BUILTIN, "", (), "object"):
            continue  # the base of every class, as when there is none
        definition = _class_of_the_workspace(context, origin)
        if definition is not None:
            found = _base_from_outside_with(context, *definition, name, seen)
            if found is not None:
                return found
            continue
        classes = _classes_it_stands_for(
            standard_object(origin) if origin is not None else None
        )
        if classes is None or any(
            name in vars(kind) for c in classes for kind in c.__mro__
        ):
            return file.text_of(base)
    return None


def _classes_it_stands_for(found: object) -> list[type] | None:
    """The classes that a base class of the standard library makes the class inherit from, as NamedTuple does."""
    if isinstance(found, type):
        return [found]
    mro_entries = getattr(found, "__mro_entries__", None)
    if mro_entries is None:
        return None
    try:
        entries = mro_entries((found,))
    except Exception:
        return None
    return list(entries) if all(isinstance(e, type) for e in entries) else None


def _class_of_the_workspace(
    context: AnalyzedWorkspace, origin: Symbol | None
) -> tuple[SourceFile, ast.ClassDef] | None:
    if origin is None:
        return None
    bindings = context.bindings.binding_occurrences_of(origin)
    if len(bindings) != 1 or not isinstance(bindings[0].node, ast.ClassDef):
        return None
    return context.file(bindings[0].file), bindings[0].node


class _Search:
    """Follows the function forward, from where the program reads it to what gets it."""

    def __init__(self, context: AnalyzedWorkspace) -> None:
        self.context = context
        self.bindings = context.bindings
        self.followed: set[object] = set()
        self.found: tuple[str, Location] | None = None
        self.functions_called = finder_of_functions_called(context)

    def check_decorators(
        self,
        file: SourceFile,
        definition: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    ) -> None:
        for decorator in definition.decorator_list:
            if self.found is None and self.is_outside_callee(
                file,
                decorator.func if isinstance(decorator, ast.Call) else decorator,
                decorator,
            ):
                self.found = (
                    f"{file.text_of(decorator)}, which decorates it",
                    file.location_of_node(decorator),
                )

    def follow_value(
        self, file: SourceFile, definition: _Function | ast.ClassDef
    ) -> None:
        if isinstance(definition, ast.Lambda):
            self.follow(file, definition)
            return
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(
            definition
        )
        for occurrence in occurrences:
            if occurrence.role is OccurrenceRole.DEFINITION:
                self.follow_symbol(occurrence.symbol)

    def follow_symbol(self, symbol: Symbol) -> None:
        if symbol in self.followed:
            return
        self.followed.add(symbol)
        for occurrence in self.bindings.occurrences_with_origin(symbol):
            if occurrence.role in (OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ):
                self.follow(self.context.file(occurrence.file), occurrence.node)

    def follow_attribute(self, name: str) -> None:
        """A method is read by its name alone, on any object."""
        if name in self.followed:
            return
        self.followed.add(name)
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if (
                    isinstance(node, ast.Attribute)
                    and node.attr == name
                    and isinstance(node.ctx, ast.Load)
                ):
                    self.follow(file, node)

    def follow(self, file: SourceFile, node: ast.AST) -> None:
        if self.found is not None or id(node) in self.followed:
            return
        self.followed.add(id(node))
        parent = self.context.parents.of(file, node)
        if isinstance(parent, ast.Call):
            if parent.func is not node:
                self.follow_argument(file, parent, node)
        elif isinstance(parent, ast.keyword):
            call = self.context.parents.of(file, parent)
            if isinstance(call, ast.Call):
                self.follow_argument(file, call, parent)
        elif isinstance(parent, _NODES_WITH_THE_VALUE_OF_A_PART):
            if not (isinstance(parent, ast.IfExp) and node is parent.test):
                if isinstance(parent, newer_syntax.NamedExpr):
                    self.follow_store(file, parent.target)
                self.follow(file, parent)
        elif isinstance(parent, (ast.Assign, ast.AnnAssign)) and parent.value is node:
            for target in (
                parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            ):
                self.follow_store(file, target)

    def follow_store(self, file: SourceFile, target: ast.expr) -> None:
        if isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                self.follow_store(file, element)
        elif isinstance(target, ast.Starred):
            self.follow_store(file, target.value)
        elif isinstance(target, ast.Name):
            for occurrence in self.bindings.module_of_file(
                file.path
            ).occurrences_of_node(target):
                self.follow_symbol(occurrence.symbol)
        elif isinstance(target, (ast.Attribute, ast.Subscript)):
            if self.is_from_outside(file, target.value):
                self.found = (
                    f"{file.text_of(target.value)}, which is not from the workspace, gets it",
                    file.location_of_node(target),
                )
            elif isinstance(target, ast.Attribute):
                self.follow_attribute(target.attr)
            else:
                self.follow_container(file, target.value)

    def follow_argument(
        self, file: SourceFile, call: ast.Call, argument: ast.AST
    ) -> None:
        if self.is_put_into_a_container(file, call.func):
            self.follow_container(file, call.func.value)
            return
        if self.is_outside_callee(file, call.func, call):
            self.found = (
                f"{file.text_of(call.func)}, which is not from the workspace, gets it",
                file.location_of_node(call),
            )
            return
        for found in self.functions_called(file, call.func):
            if found is None:
                continue
            callee_file, callee = found
            functions = (
                [callee]
                if not isinstance(callee, ast.ClassDef)
                else [
                    s
                    for s in callee.body
                    if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and s.name in _CONSTRUCTORS
                ]
            )
            for function in functions:
                for parameter in parameters_that_may_get(function, call, argument):
                    occurrences = self.bindings.module_of_file(
                        callee_file.path
                    ).occurrences_of_node(parameter)
                    for occurrence in occurrences:
                        if occurrence.role is OccurrenceRole.PARAMETER:
                            self.follow_symbol(occurrence.symbol)

    def is_put_into_a_container(self, file: SourceFile, callee: ast.expr) -> bool:
        """`handlers.append(f)` on a list, a set, or a dict, rather than on an object of the workspace or a library."""
        return (
            isinstance(callee, ast.Attribute)
            and callee.attr in METHODS_PUTTING_AN_ARGUMENT_INTO_A_CONTAINER
            and not self.is_from_outside(file, callee.value)
            and self.functions_called(file, callee) == [None]
        )

    def follow_container(self, file: SourceFile, container: ast.expr) -> None:
        """What reads the container gets the function too."""
        while isinstance(container, ast.Subscript):
            container = container.value
        if isinstance(container, ast.Attribute):
            self.follow_attribute(container.attr)
        elif isinstance(container, ast.Name):
            for occurrence in self.bindings.module_of_file(
                file.path
            ).occurrences_of_node(container):
                self.follow_symbol(occurrence.symbol)
        else:
            self.found = (
                f"{file.text_of(container)}, which is not followed, gets it",
                file.location_of_node(container),
            )

    def is_outside_callee(
        self, file: SourceFile, callee: ast.expr, call: ast.expr
    ) -> bool:
        """Whether the callee may be code outside the workspace; a builtin calls what it gets without keywords."""
        origin = origin_of_expression(self.context, file, callee)
        if origin is not None and origin.kind is SymbolKind.BUILTIN:
            return False
        if self.is_method_of_a_property(file, callee, set()):
            return False
        if origin is not None and origin.kind is SymbolKind.EXTERNAL:
            if origin.module.partition(".")[0] == "pytest":
                return False  # it passes the names of the parameters, which Rename warns about
            return (
                f"{origin.module}.{origin.name}".rstrip(".")
                not in STANDARD_DECORATORS_THAT_ADD_NO_CALLER
            )
        return any(found is None for found in self.functions_called(file, callee))

    def is_method_of_a_property(
        self, file: SourceFile, callee: ast.expr, seen: set[int]
    ) -> bool:
        """`@name.setter`, where every binding of the name is a property: it calls the function without keywords."""
        if not (
            isinstance(callee, ast.Attribute)
            and callee.attr in _METHODS_OF_PROPERTY
            and isinstance(callee.value, ast.Name)
        ):
            return False
        if id(callee) in seen:
            return True  # the setter's own binding, which the other bindings decide
        seen.add(id(callee))
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(
            callee.value
        )
        bindings = [
            b for o in occurrences for b in self.bindings.bindings_that_may_give(o)
        ]
        return bool(bindings) and all(
            isinstance(b.node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and b.node.decorator_list
            and self.makes_a_property(
                self.context.file(b.file), b.node.decorator_list[0], seen
            )
            for b in bindings
        )

    def makes_a_property(
        self, file: SourceFile, decorator: ast.expr, seen: set[int]
    ) -> bool:
        origin = origin_of_expression(self.context, file, decorator)
        return origin == Symbol(
            SymbolKind.BUILTIN, "", (), "property"
        ) or self.is_method_of_a_property(file, decorator, seen)

    def is_from_outside(self, file: SourceFile, node: ast.expr) -> bool:
        origin = origin_of_expression(self.context, file, node)
        return (
            origin is not None
            and origin.kind
            in (SymbolKind.EXTERNAL, SymbolKind.BUILTIN, SymbolKind.MODULE)
            and (
                origin.kind is not SymbolKind.MODULE
                or origin.module not in self.bindings.modules
            )
        )
