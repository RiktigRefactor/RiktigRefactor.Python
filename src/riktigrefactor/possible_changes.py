"""Finds the code that may change something that an expression reads, for a place where the expression's value is kept.

Code counts as a change unless it is known to change nothing that the expression reads. A call is followed into a function
of the workspace; of other functions only those listed here are known. An object counts as possibly the one that the
expression reads, unless it was made in the function and has not been given away.

What Python does without a call that is written counts as harmless: an operator, an iteration, or the reading of an
attribute, unless the workspace defines a property for it that does something.
"""

from __future__ import annotations

import ast
import builtins
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Tuple

from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.literals import is_immutable_literal
from riktigrefactor.plain_values import holds_only_plain_values
from riktigrefactor.semantics import (
    BINDING_ROLES,
    OccurrenceRole,
    Symbol,
    SymbolKind,
    is_dunder_name,
)
from riktigrefactor.workspace import SourceFile

Effect = Tuple[str, str]
"""What code may change: `_ATTRIBUTE` with the attribute's name, `_GLOBAL` with the variable's name, or `_CONTENTS` or
`_ANYTHING` with an empty string."""

_ATTRIBUTE = "attribute"
_GLOBAL = "global"
_CONTENTS = "contents"
_ANYTHING = "anything"
_NOTHING: frozenset[Effect] = frozenset()
_EVERYTHING: frozenset[Effect] = frozenset({(_ANYTHING, "")})
_CHANGED_CONTENTS: frozenset[Effect] = frozenset({(_CONTENTS, "")})
_MOST_CALLS_DEEP = 8

_CHANGING_METHODS = {
    name
    for changeable, fixed in ((list, tuple), (dict, ()), (set, frozenset), (bytearray, bytes))
    for name in set(dir(changeable)) - set(dir(fixed))
    if not name.startswith("_")
} - {"copy", "get", "items", "keys", "values", "fromkeys"} | {"appendleft", "extendleft", "popleft", "rotate"}  # fmt: skip
_READING_METHODS = {
    name
    for type_ in (str, bytes, int, float, complex, tuple, frozenset, range)
    for name in dir(type_)
    if not name.startswith("_")
} | {
    "copy", "findall", "finditer", "fullmatch", "get", "group", "groupdict", "groups", "isoformat", "items", "keys",
    "match", "search", "strftime", "sub", "subn", "total_seconds", "values",
}  # fmt: skip
"""Of the builtin types, compiled patterns, matches, and dates."""
_METHODS_THAT_KEEP_ONLY_THE_ELEMENTS = {"extend", "extendleft", "join", "update"}
_READING_BUILTINS = {
    "abs", "all", "any", "ascii", "bin", "bool", "bytearray", "bytes", "callable", "chr", "classmethod", "complex",
    "dict", "divmod", "enumerate", "filter", "float", "format", "frozenset", "getattr", "hasattr", "hash", "hex", "id",
    "int", "isinstance", "issubclass", "iter", "len", "list", "map", "max", "min", "object", "oct", "ord", "pow",
    "print", "property", "range", "repr", "reversed", "round", "set", "slice", "sorted", "staticmethod", "str", "sum",
    "super", "tuple", "type", "zip",
} | {
    name
    for name, value in vars(builtins).items()
    if isinstance(value, type) and issubclass(value, BaseException)
}  # fmt: skip
_NEW_CONTAINERS = ("bytearray", "dict", "list", "set")
_NEW_CONTAINERS_OF_COLLECTIONS = {
    "collections.Counter", "collections.OrderedDict", "collections.defaultdict", "collections.deque",
}  # fmt: skip
_BUILTINS_THAT_MAY_GIVE_WHAT_THEY_GET = {"getattr", "iter", "max", "min"}
_READING_MODULES = {
    "base64", "calendar", "cmath", "collections", "copy", "dataclasses", "datetime", "decimal", "enum", "fnmatch",
    "fractions", "hashlib", "html", "itertools", "keyword", "logging", "math", "numbers", "operator", "re", "shlex",
    "statistics", "string", "struct", "textwrap", "time", "typing", "unicodedata", "urllib.parse", "uuid",
}  # fmt: skip
_MODULES_THAT_READ_EVERY_ATTRIBUTE = {"copy", "dataclasses"}
_READING_MEMBERS = {
    "bisect.bisect", "bisect.bisect_left", "bisect.bisect_right", "contextlib.suppress", "functools.partial",
    "heapq.nlargest", "heapq.nsmallest", "json.dumps", "json.loads", "os.path.basename", "os.path.dirname",
    "os.path.exists", "os.path.isdir", "os.path.isfile", "os.path.join", "os.path.split", "os.path.splitext",
    "warnings.warn",
}  # fmt: skip
_FUNCTIONS_THAT_CHANGE_THEIR_FIRST_ARGUMENT = {
    "bisect.insort", "bisect.insort_left", "bisect.insort_right", "heapq.heapify", "heapq.heappop", "heapq.heappush",
    "heapq.heappushpop", "heapq.heapreplace", "operator.delitem", "operator.iadd", "operator.iand", "operator.iconcat",
    "operator.imul", "operator.ior", "operator.isub", "operator.ixor", "operator.setitem", "random.shuffle",
}  # fmt: skip
_MEMBERS_THAT_CALL_OTHER_CODE = {
    "operator.attrgetter", "operator.call", "operator.itemgetter", "operator.methodcaller",
}  # fmt: skip
_LOGGING_METHODS = {
    "critical", "debug", "error", "exception", "info", "isEnabledFor", "log", "warning",
}  # fmt: skip
_NAMES_OF_ARGUMENTS_THAT_ARE_CALLED = {"default_factory", "func", "function", "key"}
_FUNCTIONS_THAT_CALL_THEIR_FIRST_ARGUMENT = {
    "accumulate", "defaultdict", "dropwhile", "filter", "filterfalse", "map", "partial", "reduce", "starmap",
    "takewhile",
}  # fmt: skip
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_NEW_OBJECTS = (
    ast.List, ast.Set, ast.Dict, ast.ListComp, ast.SetComp, ast.DictComp, ast.JoinedStr,
)  # fmt: skip
_RUNS_OTHER_CODE = (
    ast.Await, ast.Yield, ast.YieldFrom, ast.AsyncFor, ast.AsyncWith, ast.Import, ast.ImportFrom,
)  # fmt: skip
_TYPES_WITHOUT_PARTS = {"bool", "bytes", "complex", "float", "int", "str"}
_NAMESPACES = {"__class__", "__dict__"}
_ONLY_READS_ITS_OPERANDS = (
    ast.AugAssign, ast.BinOp, ast.Compare, ast.FormattedValue, ast.Return, ast.Expr, ast.If, ast.While, ast.Assert,
)  # fmt: skip


@dataclass(frozen=True)
class _Reads:
    """What the value of an expression depends on, besides which objects its local variables hold."""

    attributes: frozenset[str]
    names: frozenset[Symbol]
    globals: frozenset[str]
    """The global variables that are not certain to keep their value."""
    contents: bool
    """What is in an object, such as its elements, or whatever an operator or a builtin reads of it."""
    anything: bool

    def may_see(self, effect: Effect) -> bool:
        kind, name = effect
        if self.anything:
            return True
        if kind == _GLOBAL:
            return name in self.globals
        if kind == _ATTRIBUTE:
            return name in self.attributes
        if kind == _CONTENTS:
            return self.contents
        return self.contents or bool(self.attributes) or bool(self.globals)


class PossibleChanges:
    def __init__(self, context: AnalyzedWorkspace, file: SourceFile) -> None:
        self.context = context
        self.file = file
        self._methods: dict[str, list[tuple[SourceFile, ast.AST]]] = {}
        """By name, what the class bodies of the workspace define with `def`."""
        self._reading_an_element_may_add_it = False
        for other in context.workspace.files.values():
            self._reading_an_element_may_add_it |= any(
                name in other.text for name in ("defaultdict", "__missing__")
            )
            for node in ast.walk(other.tree):
                if isinstance(node, _FUNCTIONS) and self._is_in_a_class(other, node):
                    self._methods.setdefault(node.name, []).append((other, node))
        self._globals = IndependentExpressions(context)
        self._effects_by_function: dict[int, frozenset[Effect]] = {}
        self._being_followed: list[int] = []
        self._is_new_by_variable: dict[Symbol, bool] = {}
        self._read_variables: frozenset[Symbol] = frozenset()

    def of_what_is_read_by(
        self,
        expression: ast.expr,
        nodes: Iterable[ast.AST],
        occurrences: Sequence[ast.expr],
    ) -> Iterator[ast.AST]:
        """Those of the nodes that may change something that the expression reads.

        A call in an occurrence counts only when it is known to change its object or its argument.
        """
        reads = self._reads(expression)
        self._read_variables = reads.names
        in_occurrences = {
            id(node) for occurrence in occurrences for node in ast.walk(occurrence)
        }
        for node in nodes:
            if id(node) in in_occurrences and not self._is_known_to_change(node):
                continue
            if any(reads.may_see(effect) for effect in self._effects(self.file, node)):
                yield node

    # ---- what the expression reads ---------------------------------------------------------------------------

    def _reads(self, expression: ast.expr) -> _Reads:
        attributes: set[str] = set()
        names: set[Symbol] = set()
        contents = anything = False
        called = {
            id(node.func) for node in ast.walk(expression) if isinstance(node, ast.Call)
        }
        for node in ast.walk(expression):
            if isinstance(node, ast.Name):
                if id(node) not in called and not self._is_a_module(self.file, node):
                    for occurrence in self._occurrences(self.file, node):
                        names.update((occurrence.symbol, *occurrence.alternatives))
            elif isinstance(node, ast.Attribute):
                if id(node) in called:
                    continue
                attributes.add(node.attr)
                anything |= node.attr in self._methods
            elif isinstance(node, ast.Call):
                contents = True
                attributes |= self._attributes_named_in(node)
                anything |= self._may_read_anything(node)
            elif isinstance(node, ast.expr) and not isinstance(node, ast.Constant):
                contents |= not _only_compares_identity(node)
        if contents and not attributes and not anything:
            contents = not all(self._has_no_parts(symbol) for symbol in names)
        if contents:
            attributes |= self._attributes_that_special_methods_read()
        changeable = {
            symbol.name
            for symbol in names
            if not symbol.scope and not self._keeps_its_value(symbol)
        }
        return _Reads(
            frozenset(attributes),
            frozenset(names),
            frozenset(changeable),
            contents,
            anything,
        )

    def _may_read_anything(self, call: ast.Call) -> bool:
        """Whether the function of a call in the expression may read more than its object and its arguments."""
        function = call.func
        if isinstance(function, ast.Attribute) and not self._is_a_module(
            self.file, function.value
        ):
            known = _READING_METHODS | _CHANGING_METHODS
            return (
                function.attr not in known
                or function.attr in self._methods
                or (
                    function.attr in ("format", "format_map")
                    and "." in getattr(function.value, "value", ".")  # `{0.total}`
                )
            )
        origin = origin_of_expression(self.context, self.file, function)
        if origin is None or origin.module in _MODULES_THAT_READ_EVERY_ATTRIBUTE:
            return True
        if _changes_its_first_argument(origin):
            return False
        names_no_attribute = _is_builtin(
            origin, "getattr", "hasattr"
        ) and not self._attributes_named_in(call)
        return (
            names_no_attribute
            or not _is_a_reading_function(origin)
            or self._effects_of_functions_passed(self.file, call) != _NOTHING
            or any(self._names_a_function(argument) for argument in call.args)
            or any(self._names_a_function(one.value) for one in call.keywords)
        )

    def _attributes_named_in(self, call: ast.Call) -> set[str]:
        """`total` in `getattr(order, "total")`."""
        if getattr(call.func, "id", None) not in ("getattr", "hasattr"):
            return set()
        return {
            argument.value
            for argument in call.args[1:2]
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
        }

    def _names_a_function(self, argument: ast.expr) -> bool:
        origin = origin_of_expression(self.context, self.file, argument)
        return origin is not None and any(
            isinstance(definition.node, (*_FUNCTIONS, ast.ClassDef))
            for definition in self.context.bindings.binding_occurrences_of(origin)
        )

    def _has_no_parts(self, symbol: Symbol) -> bool:
        """The variable holds a number, a string or the like, by what it is assigned or by its annotation."""
        if symbol.kind is not SymbolKind.BINDING:
            return False
        if symbol.is_module_global:
            return self._is_a_constant(symbol)
        bindings = self.context.bindings.binding_occurrences_of(symbol)
        return bool(bindings) and (
            all(
                binding.role is OccurrenceRole.PARAMETER
                and getattr(getattr(binding.node, "annotation", None), "id", None)
                in _TYPES_WITHOUT_PARTS
                for binding in bindings
            )
            or holds_only_plain_values(self.context, self.file, symbol)
        )

    def _keeps_its_value(self, symbol: Symbol) -> bool:
        return not symbol.is_module_global or self._globals.is_bound_once_for_good(
            symbol
        )

    def _is_a_constant(self, symbol: Symbol) -> bool:
        """`RATE` after `RATE = 1.25`, also where another file imports it."""
        origin = self.context.bindings.origin_of(symbol)
        definitions = self.context.bindings.binding_occurrences_of(origin)
        if len(definitions) != 1 or not self._keeps_its_value(symbol):
            return False
        statement = self.context.parents.of(
            self.context.file(definitions[0].file), definitions[0].node
        )
        return isinstance(statement, ast.Assign) and is_immutable_literal(
            statement.value
        )

    def _attributes_that_special_methods_read(self) -> set[str]:
        """What `__len__`, `__eq__` and so on of the workspace's classes read, which an operator or builtin calls; also
        those that a decorator such as `dataclass` writes.
        """
        read = {
            node.attr
            for name, methods in self._methods.items()
            if is_dunder_name(name) and name not in ("__init__", "__new__", "__del__")
            for _, method in methods
            for node in ast.walk(method)
            if isinstance(node, ast.Attribute)
        }
        return read | {
            statement.target.id
            for file in self.context.workspace.files.values()
            for node in ast.walk(file.tree)
            if isinstance(node, ast.ClassDef) and node.decorator_list
            for statement in node.body
            if isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
        }

    # ---- what a node may change ------------------------------------------------------------------------------

    def _is_known_to_change(self, node: ast.AST) -> bool:
        if not isinstance(node, ast.Call):
            return False
        function = node.func
        if isinstance(function, ast.Attribute) and function.attr in _CHANGING_METHODS:
            return True
        origin = origin_of_expression(self.context, self.file, function)
        return origin is not None and (
            _changes_its_first_argument(origin)
            or _is_builtin(origin, "setattr", "delattr")
        )

    def _effects(self, file: SourceFile, node: ast.AST) -> frozenset[Effect]:
        """Of the node itself, without the nodes inside it."""
        if isinstance(node, _RUNS_OTHER_CODE):
            return _EVERYTHING
        if any(one.is_async for one in getattr(node, "generators", ())):
            return _EVERYTHING
        if isinstance(node, (*_FUNCTIONS, ast.ClassDef)):
            runs_other_code = node.decorator_list or getattr(node, "keywords", None)
            return _EVERYTHING if runs_other_code else _NOTHING
        if isinstance(node, ast.With):
            is_known = all(
                self._opens_or_suppresses(file, item.context_expr)
                for item in node.items
            )
            return _NOTHING if is_known else _EVERYTHING
        if isinstance(node, ast.Name):
            return self._effects_of_name(file, node)
        if isinstance(node, ast.Attribute):
            return self._effects_of_attribute(file, node)
        if isinstance(node, ast.Subscript):
            return self._effects_of_subscript(file, node)
        if isinstance(node, ast.AugAssign):
            return self._effects_of_augmented_assignment(file, node)
        if isinstance(node, ast.Call):
            return self._effects_of_call(file, node)
        return _NOTHING

    def _effects_of_name(self, file: SourceFile, node: ast.Name) -> frozenset[Effect]:
        if isinstance(node.ctx, ast.Load):
            return _NOTHING
        return frozenset(
            (_GLOBAL, occurrence.symbol.name)
            for occurrence in self._occurrences(file, node)
            if not occurrence.symbol.scope
        )

    def _effects_of_attribute(
        self, file: SourceFile, node: ast.Attribute
    ) -> frozenset[Effect]:
        if isinstance(node.ctx, ast.Load):
            found = _NOTHING
            for other, method in self._methods.get(node.attr, ()):
                if method.decorator_list:  # type: ignore[attr-defined]
                    found |= self._effects_of_function(other, method)
            return found
        if node.attr in _NAMESPACES or node.attr in self._methods:
            return _EVERYTHING
        if self._is_new(file, node.value):
            return _NOTHING
        return frozenset({(_ATTRIBUTE, node.attr), (_GLOBAL, node.attr)})

    def _effects_of_subscript(
        self, file: SourceFile, node: ast.Subscript
    ) -> frozenset[Effect]:
        if isinstance(node.ctx, ast.Load) and (
            not self._reading_an_element_may_add_it or isinstance(node.slice, ast.Slice)
        ):
            return _NOTHING
        if self._is_new(file, node.value):
            return _NOTHING
        holds_variables = any(
            getattr(inner, "attr", None) in _NAMESPACES
            or getattr(getattr(inner, "func", None), "id", None)
            in ("vars", "globals", "locals")
            for inner in ast.walk(node.value)
        )
        is_changed = not isinstance(node.ctx, ast.Load)
        return _EVERYTHING if holds_variables and is_changed else _CHANGED_CONTENTS

    def _effects_of_augmented_assignment(
        self, file: SourceFile, node: ast.AugAssign
    ) -> frozenset[Effect]:
        """`prices += more` changes the list itself; what is assigned is an effect of the target."""
        is_harmless = (
            is_immutable_literal(node.value)
            or isinstance(node.value, ast.JoinedStr)
            or self._is_new(file, node.target)
        )
        return _NOTHING if is_harmless else _CHANGED_CONTENTS

    # ---- calls -----------------------------------------------------------------------------------------------

    def _effects_of_call(self, file: SourceFile, call: ast.Call) -> frozenset[Effect]:
        function = call.func
        if isinstance(function, ast.Attribute) and not self._is_a_module(
            file, function.value
        ):
            return self._effects_of_method_call(file, call, function)
        origin = origin_of_expression(self.context, file, function)
        if origin is None:
            return _EVERYTHING
        if _is_builtin(origin, "setattr", "delattr") and len(call.args) > 1:
            name = call.args[1]
            if isinstance(name, ast.Constant) and isinstance(name.value, str):
                return frozenset({(_ATTRIBUTE, name.value), (_GLOBAL, name.value)})
            return _EVERYTHING
        if _changes_its_first_argument(origin):
            if not call.args:
                return _EVERYTHING
            is_new = self._is_new(file, call.args[0])
            return _NOTHING if is_new else _CHANGED_CONTENTS
        if _is_builtin(origin, "open") or _is_a_reading_function(origin):
            return self._effects_of_functions_passed(file, call)
        return self._effects_of_definition(origin)

    def _effects_of_method_call(
        self, file: SourceFile, call: ast.Call, function: ast.Attribute
    ) -> frozenset[Effect]:
        name = function.attr
        if name in self._methods:
            if not self._is_own_object(file, function.value):
                return _EVERYTHING
            found = _NOTHING
            for other, method in self._methods[name]:
                found |= self._effects_of_function(other, method)
            return found
        passed = self._effects_of_functions_passed(file, call)
        if name in _CHANGING_METHODS:
            is_new = self._is_new(file, function.value)
            return passed if is_new else passed | _CHANGED_CONTENTS
        if name in _READING_METHODS and not (name == "get" and not call.args):
            return passed
        if name in _LOGGING_METHODS and self._is_a_logger(file, function.value):
            return _NOTHING
        return _EVERYTHING

    def _effects_of_definition(self, origin: Symbol) -> frozenset[Effect]:
        definitions = self.context.bindings.binding_occurrences_of(origin)
        if len(definitions) != 1 or origin.kind is not SymbolKind.BINDING:
            return _EVERYTHING
        node, file = definitions[0].node, self.context.file(definitions[0].file)
        if isinstance(node, _FUNCTIONS):
            return self._effects_of_function(file, node)
        if isinstance(node, ast.ClassDef):
            return self._effects_of_making_an_object(file, node)
        return _EVERYTHING

    def _effects_of_making_an_object(
        self, file: SourceFile, node: ast.ClassDef
    ) -> frozenset[Effect]:
        for decorator in node.decorator_list:
            called = decorator.func if isinstance(decorator, ast.Call) else decorator
            origin = origin_of_expression(self.context, file, called)
            if _dotted(origin) != "dataclasses.dataclass":
                return _EVERYTHING
        if node.keywords:
            return _EVERYTHING
        found = _NOTHING
        for base in node.bases:
            origin = origin_of_expression(self.context, file, base)
            if origin is None:
                return _EVERYTHING
            is_harmless = (
                origin.kind is SymbolKind.BUILTIN and origin.name in _READING_BUILTINS
            ) or _dotted(origin) in ("abc.ABC", "typing.NamedTuple")
            if not is_harmless:
                found |= self._effects_of_definition(origin)
        for statement in node.body:
            if isinstance(statement, _FUNCTIONS) and statement.name in (
                "__init__",
                "__new__",
                "__post_init__",
                "__setattr__",
            ):
                found |= self._effects_of_function(file, statement)
        return found

    def _effects_of_function(
        self, file: SourceFile, function: ast.AST
    ) -> frozenset[Effect]:
        """Whatever its body may do, in any order; a parameter may be any object."""
        key = id(function)
        if key in self._effects_by_function:
            return self._effects_by_function[key]
        if key in self._being_followed:
            return _NOTHING  # its effects are being added up already
        if len(self._being_followed) >= _MOST_CALLS_DEEP or any(
            getattr(decorator, "id", None)
            not in ("staticmethod", "classmethod", "property")
            for decorator in function.decorator_list  # type: ignore[attr-defined]
        ):
            return _EVERYTHING
        self._being_followed.append(key)
        found = _NOTHING
        for statement in function.body:  # type: ignore[attr-defined]
            for node in ast.walk(statement):
                found |= self._effects(file, node)
        self._being_followed.pop()
        if not self._being_followed or found >= _EVERYTHING:
            self._effects_by_function[key] = found
        return found

    def _effects_of_functions_passed(
        self, file: SourceFile, call: ast.Call
    ) -> frozenset[Effect]:
        """`sorted(orders, key=weigh)` calls `weigh`, and `map(prices.append, more)` changes `prices`."""
        name = getattr(call.func, "id", getattr(call.func, "attr", None))
        called = [
            keyword.value
            for keyword in call.keywords
            if keyword.arg in _NAMES_OF_ARGUMENTS_THAT_ARE_CALLED
        ]
        if name in _FUNCTIONS_THAT_CALL_THEIR_FIRST_ARGUMENT:
            called += call.args[:1]
        if name in ("accumulate", "groupby"):
            called += call.args[1:]
        found = _NOTHING
        for argument in called:
            found |= self._effects_of_calling(file, argument)
        for argument in (*call.args, *(keyword.value for keyword in call.keywords)):
            if (
                isinstance(argument, ast.Attribute)
                and argument.attr in _CHANGING_METHODS
                and not self._is_new(file, argument.value)
            ):
                return _EVERYTHING
        return found

    def _effects_of_calling(
        self, file: SourceFile, function: ast.expr
    ) -> frozenset[Effect]:
        """What it does to be called some time, when only the function itself is written."""
        if isinstance(function, (ast.Constant, ast.Lambda)):
            return _NOTHING  # what is written in a lambda is counted by itself
        if isinstance(function, ast.Attribute) and not self._is_a_module(
            file, function.value
        ):
            is_known = (
                function.attr in _READING_METHODS and function.attr not in self._methods
            )
            return _NOTHING if is_known else _EVERYTHING
        origin = origin_of_expression(self.context, file, function)
        if origin is None:
            return _EVERYTHING
        if _is_a_reading_function(origin):
            return _NOTHING
        return self._effects_of_definition(origin)

    def _opens_or_suppresses(self, file: SourceFile, node: ast.expr) -> bool:
        if not isinstance(node, ast.Call):
            return False
        origin = origin_of_expression(self.context, file, node.func)
        return origin is not None and (
            _is_builtin(origin, "open") or _dotted(origin) == "contextlib.suppress"
        )

    def _is_a_logger(self, file: SourceFile, node: ast.expr) -> bool:
        """A variable that is only ever assigned `logging.getLogger(...)`."""
        occurrences = self._occurrences(file, node)
        if not isinstance(node, ast.Name) or len(occurrences) != 1:
            return False
        bindings = self.context.bindings.binding_occurrences_of(
            self.context.bindings.origin_of(occurrences[0].symbol)
        )
        for binding in bindings:
            binding_file = self.context.file(binding.file)
            statement = self.context.parents.of(binding_file, binding.node)
            value = getattr(statement, "value", None)
            if not isinstance(statement, ast.Assign) or not isinstance(value, ast.Call):
                return False
            made_by = origin_of_expression(self.context, binding_file, value.func)
            if _dotted(made_by) != "logging.getLogger":
                return False
        return bool(bindings)

    # ---- objects ---------------------------------------------------------------------------------------------

    def _occurrences(self, file: SourceFile, node: ast.AST):
        return self.context.bindings.module_of_file(file.path).occurrences_of_node(node)

    def _is_a_module(self, file: SourceFile, node: ast.expr) -> bool:
        origin = origin_of_expression(self.context, file, node)
        return origin is not None and (
            origin.kind is SymbolKind.MODULE
            or (origin.kind is SymbolKind.EXTERNAL and not origin.name)
            or _dotted(origin) == "os.path"
        )

    def _is_in_a_class(self, file: SourceFile, function: ast.AST) -> bool:
        parent = self.context.parents.of(file, function)
        while isinstance(parent, (ast.If, ast.Try)):
            parent = self.context.parents.of(file, parent)
        return isinstance(parent, ast.ClassDef)

    def _is_own_object(self, file: SourceFile, node: ast.expr) -> bool:
        """`self`, `cls` or `super()` in a method: its methods are those of the workspace's classes."""
        if isinstance(node, ast.Call):
            return getattr(node.func, "id", None) == "super"
        method = self._method_around(file, node)
        if not isinstance(node, ast.Name) or method is None:
            return False
        parameters = [*method.args.posonlyargs, *method.args.args]
        return bool(parameters) and any(
            occurrence.symbol == parameter.symbol
            for occurrence in self._occurrences(file, node)
            for parameter in self._occurrences(file, parameters[0])
        )

    def _method_around(self, file: SourceFile, node: ast.AST):
        parent = self.context.parents.of(file, node)
        while parent is not None:
            if isinstance(parent, _FUNCTIONS) and self._is_in_a_class(file, parent):
                return parent
            parent = self.context.parents.of(file, parent)
        return None

    def _is_new(self, file: SourceFile, node: ast.expr) -> bool:
        """A variable of a function that holds only objects that were made there, and that nothing else has got."""
        if not isinstance(node, ast.Name):
            return False
        occurrences = self._occurrences(file, node)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            return False
        symbol = occurrences[0].symbol
        if symbol in self._read_variables or not symbol.scope:
            return False
        if symbol not in self._is_new_by_variable:
            self._is_new_by_variable[symbol] = False  # while it is being found
            self._is_new_by_variable[symbol] = self._find_is_new(file, node, symbol)
        return self._is_new_by_variable[symbol]

    def _find_is_new(self, file: SourceFile, node: ast.Name, symbol: Symbol) -> bool:
        if symbol.kind is not SymbolKind.BINDING:
            return False
        method = self._method_around(file, node)
        is_being_made = (
            method is not None
            and method.name in ("__init__", "__post_init__")
            and self._is_own_object(file, node)
        )
        for occurrence in self.context.bindings.occurrences_of(symbol):
            if occurrence.role in BINDING_ROLES:
                is_the_parameter = occurrence.role is OccurrenceRole.PARAMETER
                if not (is_being_made and is_the_parameter) and not (
                    self._is_given_a_new_object(file, occurrence.node)
                ):
                    return False
            elif occurrence.role is OccurrenceRole.READ and not is_being_made:
                if self._may_give_away(file, occurrence.node):
                    return False
        return True

    def _is_given_a_new_object(self, file: SourceFile, target: ast.AST) -> bool:
        statement = self.context.parents.of(file, target)
        if isinstance(statement, ast.AugAssign):
            return True  # `total += more` changes the new object, or makes another
        if isinstance(statement, ast.Assign):
            if len(statement.targets) != 1 or statement.targets[0] is not target:
                return False
        elif not isinstance(statement, ast.AnnAssign):
            return False
        value = statement.value
        if value is None or isinstance(value, _NEW_OBJECTS):
            return True
        if is_immutable_literal(value):
            return True
        if not isinstance(value, ast.Call):
            return False
        origin = origin_of_expression(self.context, file, value.func)
        if origin is None:
            return False
        if (
            _is_builtin(origin, *_NEW_CONTAINERS)
            or _dotted(origin) in _NEW_CONTAINERS_OF_COLLECTIONS
        ):
            return True
        definitions = self.context.bindings.binding_occurrences_of(origin)
        return (
            len(definitions) == 1
            and isinstance(definitions[0].node, ast.ClassDef)
            and not self._effects_of_definition(origin)
        )

    def _may_give_away(self, file: SourceFile, read: ast.AST) -> bool:
        """Whether another variable or object may hold the object after this use of the variable."""
        parent = self.context.parents.of(file, read)
        if isinstance(parent, ast.Attribute):
            around = self.context.parents.of(file, parent)
            if isinstance(around, ast.Call) and around.func is parent:
                return parent.attr in self._methods
            return isinstance(parent.ctx, ast.Load) and (
                parent.attr in _CHANGING_METHODS | _READING_METHODS | _NAMESPACES
                or parent.attr in self._methods
            )
        if isinstance(parent, ast.Subscript):
            return parent.value is not read
        if isinstance(parent, (ast.For, ast.comprehension)):
            return parent.iter is not read
        if isinstance(parent, ast.UnaryOp):
            return not isinstance(parent.op, ast.Not)
        if not isinstance(parent, ast.Call):
            return not isinstance(parent, _ONLY_READS_ITS_OPERANDS)
        function = parent.func
        if isinstance(function, ast.Attribute) and not self._is_a_module(
            file, function.value
        ):
            return function.attr not in _METHODS_THAT_KEEP_ONLY_THE_ELEMENTS
        origin = origin_of_expression(self.context, file, function)
        return (
            function is read
            or origin is None
            or origin.kind is not SymbolKind.BUILTIN
            or origin.name not in _READING_BUILTINS
            or origin.name in _BUILTINS_THAT_MAY_GIVE_WHAT_THEY_GET
        )


def _only_compares_identity(node: ast.AST) -> bool:
    """`a is None`, and `and`, `or` and `not` of these, which read nothing of the objects."""
    if isinstance(node, ast.Compare):
        return all(isinstance(operator, (ast.Is, ast.IsNot)) for operator in node.ops)
    if isinstance(node, ast.BoolOp):
        return all(map(_only_compares_identity, node.values))
    return (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.Not)
        and _only_compares_identity(node.operand)
    )


def _is_builtin(origin: Symbol, *names: str) -> bool:
    return origin.kind is SymbolKind.BUILTIN and origin.name in names


def _dotted(origin: Symbol | None) -> str:
    if origin is None or origin.kind is not SymbolKind.EXTERNAL:
        return ""
    module = "os.path" if origin.module in ("posixpath", "ntpath") else origin.module
    return f"{module}.{origin.name}".rstrip(".")


def _changes_its_first_argument(origin: Symbol) -> bool:
    return (
        _is_builtin(origin, "next")
        or _dotted(origin) in _FUNCTIONS_THAT_CHANGE_THEIR_FIRST_ARGUMENT
    )


def _is_a_reading_function(origin: Symbol) -> bool:
    if origin.kind is SymbolKind.BUILTIN:
        return origin.name in _READING_BUILTINS
    path = _dotted(origin)
    module, _, member = path.rpartition(".")
    return path in _READING_MEMBERS or (
        module in _READING_MODULES
        and bool(member)
        and path not in _MEMBERS_THAT_CALL_OTHER_CODE
        and path not in _FUNCTIONS_THAT_CHANGE_THEIR_FIRST_ARGUMENT
    )
