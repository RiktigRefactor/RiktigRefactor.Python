"""What the type hints of the workspace say an object is, for the option `trustTypeHints`.

Nothing checks a hint when the program runs, so none of this is proof: only code that got the option may ask, and what it
gets has the hints that it rests on, for a warning at each. See docs/rename.md, "Type hints".

The inference takes only steps that a reader would take: an assignment, the declared result of a call, an attribute, an
item of a collection. Everything else is `NotKnown`, with the reason and the place, which a refusal repeats.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Union

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.closed_classes import METHODS_RECEIVING_THE_CLASS, symbol_of_class
from riktigrefactor.dynamic_access import calls_that_may_be_of
from riktigrefactor.names_in_strings import global_may_be_rebound
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.standard_object import (
    CLASS,
    OBJECT,
    TYPE,
    StandardObject,
    builtin_class,
)
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.workspace import SourceFile

if TYPE_CHECKING:
    from riktigrefactor.class_families import ClassDefinition, ClassFamilies, Family

_FUNCTION_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_MOST_STEPS_FOR_ONE_QUESTION = 3000
_MOST_NESTED_QUESTIONS = 60
_MOST_ROUNDS_FOR_A_VARIABLE_THAT_DEPENDS_ON_ITSELF = 6

_TYPING_MODULES = {"typing", "typing_extensions"}
_WRAPPERS_AROUND_A_TYPE = {
    "Annotated", "ClassVar", "Final", "NotRequired", "ReadOnly", "Required"
}  # fmt: skip
_DICT = builtin_class("dict")
_FLOAT = builtin_class("float")
_FROZENSET = builtin_class("frozenset")
_INT = builtin_class("int")
_LIST = builtin_class("list")
_SET = builtin_class("set")
_STR = builtin_class("str")
_TUPLE = builtin_class("tuple")
_ABC_META = StandardObject("abc", "ABCMeta", "ABCMeta", CLASS)
_ENUM = StandardObject("enum", "Enum", "Enum", CLASS)
_COROUTINE = StandardObject("types", "CoroutineType", "coroutine", CLASS)
_NONE_TYPE = StandardObject("types", "NoneType", "NoneType", CLASS)
_ELLIPSIS_TYPE = StandardObject("types", "EllipsisType", "ellipsis", CLASS)


def _of_collections(name: str) -> StandardObject:
    return StandardObject("collections", name, name, CLASS)


def _abstract_collection(name: str) -> StandardObject:
    return StandardObject("collections.abc", name, name, CLASS)


_COUNTER = _of_collections("Counter")
_DEQUE = _of_collections("deque")
_CLASSES_THAT_TYPING_NAMES = {
    "ChainMap": _of_collections("ChainMap"),
    "Counter": _COUNTER,
    "DefaultDict": _of_collections("defaultdict"),
    "Deque": _DEQUE,
    "Dict": _DICT,
    "FrozenSet": _FROZENSET,
    "List": _LIST,
    "OrderedDict": _of_collections("OrderedDict"),
    "Set": _SET,
    "Text": _STR,
    "Tuple": _TUPLE,
}
_ALSO_ACCEPTED_FOR = {
    builtin_class("bytes"): (builtin_class("bytearray"), builtin_class("memoryview")),
    builtin_class("complex"): (_FLOAT, _INT),
    _FLOAT: (_INT,),
}
"""What type checkers let code pass for a hint, although it is of no subclass (PEP 484, "The numeric tower"). A type test
such as `isinstance(x, float)` means only the class itself."""
_ABSTRACT_COLLECTIONS = {
    "AbstractSet": "Set",
    "AsyncGenerator": "AsyncGenerator",
    "AsyncIterable": "AsyncIterable",
    "AsyncIterator": "AsyncIterator",
    "Awaitable": "Awaitable",
    "Collection": "Collection",
    "Coroutine": "Coroutine",
    "Generator": "Generator",
    "ItemsView": "ItemsView",
    "Iterable": "Iterable",
    "Iterator": "Iterator",
    "KeysView": "KeysView",
    "Mapping": "Mapping",
    "MutableMapping": "MutableMapping",
    "MutableSequence": "MutableSequence",
    "MutableSet": "MutableSet",
    "Reversible": "Reversible",
    "Sequence": "Sequence",
    "ValuesView": "ValuesView",
}
"""The names in `typing` of those of `collections.abc`."""
_CLASSES_WHOSE_FIRST_TYPE_IS_THAT_OF_THE_ITEMS = {
    _abstract_collection("AsyncGenerator"),
    _abstract_collection("Generator"),
    StandardObject(
        "contextlib", "AbstractContextManager", "AbstractContextManager", CLASS
    ),
}
_DECORATORS_KEEPING_THE_RESULT = {
    ("abc", "abstractmethod"),
    ("functools", "cache"),
    ("functools", "lru_cache"),
    ("functools", "wraps"),
    ("typing", "final"),
    ("typing", "overload"),
    ("typing", "override"),
    ("typing_extensions", "final"),
    ("typing_extensions", "overload"),
    ("typing_extensions", "override"),
}
_DECORATORS_MAKING_A_PROPERTY = {
    ("abc", "abstractproperty"),
    ("functools", "cached_property"),
}
_DECORATORS_MAKING_A_CONTEXT_MANAGER = {
    ("contextlib", "asynccontextmanager"),
    ("contextlib", "contextmanager"),
}
_BUILTINS_COPYING_ITEMS = {
    "frozenset": _FROZENSET,
    "iter": _LIST,
    "list": _LIST,
    "reversed": _LIST,
    "set": _SET,
    "sorted": _LIST,
    "tuple": _LIST,  # its length is not known, so it counts as a list
}
_METHODS_THAT_CONTROL_ATTRIBUTES = {
    "__delattr__", "__getattr__", "__getattribute__", "__setattr__", "__slots__"
}  # fmt: skip
_FUNCTIONS_SETTING_ATTRIBUTES_BY_NAME = SuspectPaths(
    "builtins.delattr",
    "builtins.object.__setattr__",
    "builtins.setattr",
    "builtins.type.__setattr__",
    "unittest.mock.patch",
    "unittest.mock.patch.multiple",
    "unittest.mock.patch.object",
    "*.__setattr__",
    "*.delattr",
    "*.multiple",
    "*.object",
    "*.patch",
    "*.setattr",
)


@dataclass(frozen=True)
class Hint:
    text: str
    """What is believed, such as "the type hint `order: Order`"."""
    location: Location


@dataclass(frozen=True)
class NotKnown:
    why: str
    location: Location | None = None


@dataclass(frozen=True)
class OneOf:
    """An object of the class, or of a subclass of it; with `is_the_class`, the class or a subclass itself."""

    of_workspace: Symbol | None = None
    of_library: StandardObject | None = None
    is_the_class: bool = False
    items: tuple[Type, ...] = ()
    """Of a collection: what its items are; for a mapping, its keys and its values."""
    has_one_type_for_each_item: bool = False
    """`tuple[int, Order]`"""
    is_a_new_collection: bool = False
    """What it holds is known only where it is made, since other code can add anything to it."""


@dataclass(frozen=True)
class Known:
    """One of these, when the hints are true."""

    choices: frozenset[OneOf]
    hints: frozenset[Hint] = frozenset()

    def resting_also_on(self, hints: Iterable[Hint]) -> Known:
        return Known(self.choices, self.hints | frozenset(hints))


Type = Union[Known, NotKnown]

_NOTHING_YET = Known(frozenset())
_NONE = OneOf(of_library=_NONE_TYPE)


def _class_of_constant(value: object) -> StandardObject:
    if value is None:
        return _NONE_TYPE
    return _ELLIPSIS_TYPE if value is ... else builtin_class(type(value).__name__)


def _library(found: StandardObject, *items: Type) -> Known:
    return Known(frozenset({OneOf(of_library=found, items=items)}))


def _union(types: Iterable[Type]) -> Type:
    choices: frozenset[OneOf] = frozenset()
    hints: frozenset[Hint] = frozenset()
    for one in types:
        if isinstance(one, NotKnown):
            return one
        choices |= one.choices
        hints |= one.hints
    return Known(choices, hints)


def _new_collection(found: StandardObject, *items: Type) -> Known:
    return Known(
        frozenset(
            {OneOf(of_library=found, items=items, is_a_new_collection=True)},
        )
    )


def _kept_in_a_variable(found: Type) -> Type:
    """The items of a new collection are not known any more."""
    if isinstance(found, NotKnown):
        return found
    choices = []
    for choice in found.choices:
        items = choice.items
        if choice.is_a_new_collection:
            items = ()
        elif choice.has_one_type_for_each_item:
            items = tuple(_kept_in_a_variable(item) for item in items)
        choices.append(replace(choice, items=items, is_a_new_collection=False))
    return Known(frozenset(choices), found.hints)


class _TooManySteps(Exception):
    pass


@dataclass(frozen=True)
class IsOfFamily:
    """The object is of the family, or something that has no attribute with the name."""

    hints: frozenset[Hint]


@dataclass(frozen=True)
class IsAnotherObject:
    hints: frozenset[Hint]


class TypeHints:
    def __init__(self, families: ClassFamilies) -> None:
        self.families = families
        self.context = families.context
        self.bindings = families.bindings
        self.target = self.context.workspace.target
        self._answers: dict[object, Type] = {}
        self._assumed: dict[object, Type] = {}
        """The questions that are being answered, with what is assumed about each when it depends on itself."""
        self._assumptions_used: set[object] = set()
        self._steps = 0

    # ---- questions ----

    def settle(
        self, file: SourceFile, receiver: ast.expr, family: Family, name: str
    ) -> IsOfFamily | IsAnotherObject | NotKnown:
        """Whether `receiver.name` is that of the family."""
        found = self.type_of(file, receiver)
        if isinstance(found, NotKnown):
            return found
        of_family = {c for c in found.choices if c.of_workspace in family}
        others = found.choices - of_family - {_NONE}
        for choice in of_family:
            if self._is_protocol(choice.of_workspace):
                return NotKnown(
                    f"{choice.of_workspace.name} is a protocol, which any class can satisfy",
                    self._first_location(found, file, receiver),
                )
        if not found.choices:
            return NotKnown("this code gets no value", file.location_of_node(receiver))
        for choice in others:
            why = self._why_it_may_be_of_the_family(
                choice
            ) or self._why_the_family_may_be_based_on(choice, family)
            if why is not None:
                return NotKnown(why, self._first_location(found, file, receiver))
        if of_family:
            for choice in others:
                if self._may_have(choice, name, family):
                    return NotKnown(
                        f"it may also be {self._describe(choice)}, which may have {name} too",
                        self._first_location(found, file, receiver),
                    )
        hints = found.hints or {
            Hint(
                f"`{file.text_of(receiver)}`, which the code gives {self._describe_all(found)},",
                file.location_of_node(receiver),
            )
        }
        settled = IsOfFamily if of_family else IsAnotherObject
        return settled(frozenset(hints))

    def class_of(self, file: SourceFile, node: ast.expr) -> Symbol | None:
        """A class of the workspace, when the value can be of one family only."""
        found = self.type_of(file, node)
        if isinstance(found, NotKnown):
            return None
        symbols = [c.of_workspace for c in found.choices if c.of_workspace is not None]
        if len({self.families.family_of(symbol) for symbol in symbols}) != 1:
            return None
        return min(symbols, key=lambda s: (s.module, s.name))

    def type_of(self, file: SourceFile, node: ast.expr) -> Type:
        if self._assumed:
            return self._answer(node, lambda: self._type_of_expression(file, node))
        self._steps = 0
        try:
            return self._answer(node, lambda: self._type_of_expression(file, node))
        except (_TooManySteps, RecursionError):
            self._assumed.clear()
            self._assumptions_used.clear()
            self._answers[node] = NotKnown(
                "following it takes too many steps", file.location_of_node(node)
            )
            return self._answers[node]

    def _answer(self, question: object, find: Callable[[], Type]) -> Type:
        """What `find` gives; for a question that depends on itself, such as the type of `x` in `x = x.next`, the smallest
        answer that agrees with itself.
        """
        if question in self._answers:
            return self._answers[question]
        if question in self._assumed:
            self._assumptions_used.add(question)
            return self._assumed[question]
        self._steps += 1
        if (
            self._steps > _MOST_STEPS_FOR_ONE_QUESTION
            or len(self._assumed) > _MOST_NESTED_QUESTIONS
        ):
            raise _TooManySteps
        used_around = self._assumptions_used
        found: Type = _NOTHING_YET
        for _ in range(_MOST_ROUNDS_FOR_A_VARIABLE_THAT_DEPENDS_ON_ITSELF):
            assumed = found
            self._assumed[question] = assumed
            self._assumptions_used = set()
            found = find()
            del self._assumed[question]
            if question not in self._assumptions_used or found == assumed:
                break
        else:
            found = NotKnown("what it holds depends on itself")
        used = self._assumptions_used - {question}
        self._assumptions_used = used_around | used
        if not used:
            self._answers[question] = found
        return found

    # ---- which objects can be of a family ----

    def _why_it_may_be_of_the_family(self, choice: OneOf) -> str | None:
        """Of a class outside the family: whether an object of the family can count as one of it all the same."""
        if choice.of_workspace is None:
            found = choice.of_library
            if found in (OBJECT, TYPE) or self.target.is_subclass(
                self.target.metaclass_of(found), _ABC_META
            ):
                return f"{found.name} can be an object of any class"
            return None
        name = choice.of_workspace.name
        for ancestor in self._ancestors(choice.of_workspace):
            if ancestor is None:
                return f"{name} has a base class that the tool cannot follow"
        if self._may_be_another_class(choice.of_workspace):
            return f"{name} may be bound to another class"
        if self._is_protocol(choice.of_workspace):
            return f"{name} is a protocol, which any class can satisfy"
        if self._registers_other_classes(choice.of_workspace):
            return f"{name} registers other classes as its subclasses"
        return None

    def _why_the_family_may_be_based_on(
        self, choice: OneOf, family: Family
    ) -> str | None:
        """An object of `class Order(dict)` is a `dict` too."""
        if choice.of_library is None:
            return None
        for member, base in self.families.standard_bases(family):
            classes = self.target.classes_it_stands_for(base)
            if classes is None or any(
                self.target.is_subclass(c, choice.of_library) for c in classes
            ):
                return f"an object of {choice.of_library.name} can be an object of {member.node.name}"
        return None

    def _may_be_another_class(self, class_symbol: Symbol) -> bool:
        return any(
            not isinstance(binding.node, ast.ClassDef)
            for binding in self.bindings.binding_occurrences_of(class_symbol)
        ) or global_may_be_rebound(self.context, class_symbol)

    def _is_protocol(self, class_symbol: Symbol) -> bool:
        return any(
            origin is not None
            and origin.kind is SymbolKind.EXTERNAL
            and (origin.module, origin.name)
            in {(module, "Protocol") for module in _TYPING_MODULES}
            for definition in self.families.definitions[class_symbol]
            for base in definition.node.bases
            for origin in [
                origin_of_expression(
                    self.context, definition.file, _without_subscript(base)
                )
            ]
        )

    def _registers_other_classes(self, class_symbol: Symbol) -> bool:
        family = self.families.family_of(class_symbol)
        return any(
            isinstance(occurrence.node, ast.Attribute)
            and occurrence.symbol.name == "register"
            and self.families.class_named_by(
                self.context.file(occurrence.file), occurrence.node.value
            )
            in family
            for occurrence in self._attributes_named("register")
        )

    def _may_have(self, choice: OneOf, name: str, family: Family) -> bool:
        """Whether an object that is not of the family may have an attribute with the name."""
        if choice.of_workspace is None:
            if self.target.has_attribute(choice.of_library, name):
                return True
        else:
            its_family = self.families.family_of(choice.of_workspace)
            if self.families.why_not_understood(
                its_family
            ) or self.families.why_a_base_may_use(its_family, {name}):
                return True
        for symbol, definitions in self.families.definitions.items():
            can_be_what_is_there = symbol not in family and (
                self._is_subclass(symbol, choice) or None in self._ancestors(symbol)
            )
            if can_be_what_is_there and any(
                self.families.bindings_in_class(definition, name)
                for definition in definitions
            ):
                return True
        return any(
            occurrence.role is OccurrenceRole.ATTRIBUTE_WRITE
            for occurrence in self._attributes_named(name)
        )

    def _attributes_named(self, name: str) -> list[Occurrence]:
        return self.bindings.occurrences_of(Symbol(SymbolKind.ATTRIBUTE, "", (), name))

    def _bases(
        self, class_symbol: Symbol
    ) -> Iterator[Symbol | StandardObject | str | None]:
        """Classes of the workspace, of the standard library, the names of others, and None for what is not known."""
        for definition in self.families.definitions[class_symbol]:
            for base in definition.node.bases:
                expression = _without_subscript(base)
                named = self.families.class_named_by(definition.file, expression)
                origin = origin_of_expression(self.context, definition.file, expression)
                if named is not None:
                    yield named
                elif origin is None or origin.kind not in (
                    SymbolKind.BUILTIN,
                    SymbolKind.EXTERNAL,
                ):
                    yield None
                else:
                    base_class = standard_object(self.context, origin)
                    classes = (
                        None
                        if base_class is None
                        else self.target.classes_it_stands_for(base_class)
                    )
                    if classes is None:
                        yield origin.name
                    else:
                        yield from classes

    def _ancestors(
        self, class_symbol: Symbol
    ) -> list[Symbol | StandardObject | str | None]:
        """The class itself first, then its bases, those of the nearest classes first."""
        found: list[Symbol | StandardObject | str | None] = [class_symbol]
        for ancestor in found:
            if isinstance(ancestor, Symbol):
                found.extend(b for b in self._bases(ancestor) if b not in found)
        return found

    def _is_subclass(self, class_symbol: Symbol, of: OneOf) -> bool:
        wanted = of.of_workspace if of.of_workspace is not None else of.of_library
        return any(
            ancestor == wanted
            or (
                isinstance(ancestor, StandardObject)
                and isinstance(wanted, StandardObject)
                and self.target.is_subclass(ancestor, wanted)
            )
            for ancestor in self._ancestors(class_symbol)
        )

    def _contradict(self, declared: Known, given: Type) -> bool:
        """Whether the value certainly is none of what is declared."""
        if isinstance(given, NotKnown) or not declared.choices:
            return False
        return any(
            not any(self._may_be_given(choice, one) for one in declared.choices)
            for choice in given.choices
            if choice != _NONE
        )

    def _may_be_given(self, choice: OneOf, declared: OneOf) -> bool:
        if declared.of_workspace is None:
            return choice.of_workspace is None or (
                self._why_it_may_be_of_the_family(declared) is not None
                or self._is_subclass(choice.of_workspace, declared)
                or None in self._ancestors(choice.of_workspace)
            )
        if self._why_it_may_be_of_the_family(declared) is not None:
            return True
        return choice.of_workspace in self.families.family_of(declared.of_workspace)

    def _describe(self, choice: OneOf) -> str:
        if choice == _NONE:
            return "None"
        name = (
            choice.of_library.name
            if choice.of_workspace is None
            else choice.of_workspace.name
        )
        return f"the class {name}" if choice.is_the_class else f"an object of {name}"

    def _describe_all(self, found: Known) -> str:
        return " or ".join(sorted(self._describe(choice) for choice in found.choices))

    @staticmethod
    def _first_location(found: Known, file: SourceFile, node: ast.AST) -> Location:
        if not found.hints:
            return file.location_of_node(node)
        return min(
            (hint.location for hint in found.hints),
            key=lambda location: (
                location.file,
                location.start.line,
                location.start.column,
            ),
        )

    # ---- expressions ----

    def _type_of_expression(self, file: SourceFile, node: ast.expr) -> Type:
        if isinstance(node, ast.Constant):
            return _library(_class_of_constant(node.value))
        if isinstance(node, ast.JoinedStr):
            return _library(_STR)
        if isinstance(node, ast.Name):
            return self._type_of_name(file, node)
        if isinstance(node, ast.Attribute):
            return self._type_of_attribute(file, node)
        if isinstance(node, ast.Call):
            return self._type_of_call(file, node)
        if isinstance(node, newer_syntax.NamedExpr):
            return self.type_of(file, node.value)
        if isinstance(node, ast.IfExp):
            return _union([self.type_of(file, p) for p in (node.body, node.orelse)])
        if isinstance(node, ast.BoolOp):
            return _union([self.type_of(file, value) for value in node.values])
        if isinstance(node, ast.Await):
            return self._each(
                self.type_of(file, node.value),
                lambda choice: (
                    choice.items[-1]
                    if choice.items
                    and self._is_any(
                        choice.of_library, _abstract_collection("Awaitable")
                    )
                    else NotKnown("what `await` gives is not declared")
                ),
            )
        if isinstance(node, ast.Subscript):
            return self._each(
                self.type_of(file, node.value),
                lambda choice: self._item_at(choice, node.slice),
            )
        if isinstance(node, (ast.List, ast.Set, ast.Tuple)):
            items = [self.type_of(file, item) for item in node.elts]
            if isinstance(node, ast.Tuple) and not any(
                isinstance(item, ast.Starred) for item in node.elts
            ):
                return Known(
                    frozenset(
                        {OneOf(None, _TUPLE, False, tuple(items), True)},
                    )
                )
            collection = _SET if isinstance(node, ast.Set) else _LIST
            return _new_collection(collection, *([_union(items)] if items else []))
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            collection = _SET if isinstance(node, ast.SetComp) else _LIST
            return _new_collection(collection, self.type_of(file, node.elt))
        if isinstance(node, ast.Dict):
            if None in node.keys or not node.keys:
                return _library(_DICT)
            return _new_collection(
                _DICT,
                _union([self.type_of(file, key) for key in node.keys if key]),
                _union([self.type_of(file, value) for value in node.values]),
            )
        if isinstance(node, ast.DictComp):
            if node.value is None:  # `{**each for each in all}`
                return _library(_DICT)
            return _new_collection(
                _DICT, self.type_of(file, node.key), self.type_of(file, node.value)
            )
        return NotKnown(
            f"nothing says what `{_shortened(file.text_of(node))}` is",
            file.location_of_node(node),
        )

    def _each(self, found: Type, find: Callable[[OneOf], Type]) -> Type:
        if isinstance(found, NotKnown):
            return found
        results = _union([find(choice) for choice in found.choices if choice != _NONE])
        return (
            results
            if isinstance(results, NotKnown)
            else results.resting_also_on(found.hints)
        )

    # ---- names ----

    def _type_of_name(self, file: SourceFile, node: ast.Name) -> Type:
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(node)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            return NotKnown(
                f"what {node.id} is depends on the class body around it",
                file.location_of_node(node),
            )
        origin = origin_of_expression(self.context, file, node)
        if origin is None:
            return NotKnown(
                f"{node.id} can be more than one thing", file.location_of_node(node)
            )
        found = self._type_of_symbol(origin, file, node)
        if origin.kind is not SymbolKind.BINDING:
            return found
        return self._narrowed(file, node, occurrences[0], found)

    def _type_of_symbol(self, origin: Symbol, file: SourceFile, node: ast.expr) -> Type:
        if origin in self.families.definitions:
            return Known(frozenset({OneOf(origin, is_the_class=True)}))
        if origin.kind is SymbolKind.BINDING:
            return self._answer(origin, lambda: self._type_of_variable(origin))
        found = standard_object(self.context, origin)
        if found is not None and found.is_class:
            return Known(frozenset({OneOf(of_library=found, is_the_class=True)}))
        return NotKnown(
            f"nothing says what `{_shortened(file.text_of(node))}` is",
            file.location_of_node(node),
        )

    def _type_of_variable(self, variable: Symbol) -> Type:
        bindings = self.bindings.binding_occurrences_of(variable)
        if variable.scope and variable.scope[-1].kind is ScopeKind.CLASS:
            return NotKnown(f"{variable.name} is a name of a class body")
        declared = []
        given = []
        for binding in bindings:
            file = self.context.file(binding.file)
            hinted = self._declared_at(file, binding)
            if hinted is not None:
                declared.append(hinted)
            if binding.role is OccurrenceRole.PARAMETER:
                default = _default_of(binding.scope.node, binding.parameter_node)
                if default is not None and hinted is not None:
                    given.append((file, binding, self.type_of(file, default)))
            elif binding.role is not OccurrenceRole.ANNOTATION_ONLY:
                given.append((file, binding, self._given_by(file, binding.node)))
        if not declared and self._other_modules_may_set(variable):
            return NotKnown(f"other code may give {variable.name} another value")
        return self._declared_or_given(variable.name, declared, given)

    def _other_modules_may_set(self, variable: Symbol) -> bool:
        return variable.is_module_global and (
            global_may_be_rebound(self.context, variable)
            or self.families.may_be_set_through_an_object(variable.name)
        )

    def _declared_or_given(
        self,
        name: str,
        declared: list[Type],
        given: list[tuple[SourceFile, Occurrence, Type]],
    ) -> Type:
        if not declared:
            if not given:
                return NotKnown(f"{name} has no type hint")
            return _union([_kept_in_a_variable(value) for _, _, value in given])
        found = _union(declared)
        if isinstance(found, NotKnown):
            return found
        for file, binding, value in given:
            if isinstance(value, NotKnown) and isinstance(
                self.context.parents.of(file, binding.node), ast.withitem
            ):
                return NotKnown(
                    f"`with` gives {name} something else than its type hint may say",
                    _location(file, binding),
                )
            if self._contradict(found, value):
                return NotKnown(
                    f"the type hint of {name} says {self._describe_all(found)}, and the code gives it "
                    f"{self._describe_all(value)}",
                    _location(file, binding),
                )
        return found

    def _declared_at(self, file: SourceFile, binding: Occurrence) -> Type | None:
        """What the binding declares; None when it has no hint and other bindings may tell."""
        if binding.role is OccurrenceRole.PARAMETER:
            node = binding.parameter_node
            function = binding.scope.function_node
            if node.annotation is not None:
                found = self._type_of_annotation(
                    file, node.annotation, self._own_type_at(file, node)
                )
                found = _with_hint(
                    found, f"the type hint `{file.text_of(node)}`", _place(file, node)
                )
                if node is function.args.vararg:
                    return _library(_TUPLE, found)
                if node is function.args.kwarg:
                    return _library(_DICT, _library(_STR), found)
                return found
            return self._type_of_receiver_parameter(file, binding) or NotKnown(
                f"{node.arg} has no type hint", file.location_of_node(node)
            )
        statement = self.context.parents.of(file, binding.node)
        if isinstance(statement, ast.AnnAssign) and statement.target is binding.node:
            return self._type_of_annotated_assignment(file, statement)
        return None

    def _type_of_annotated_assignment(
        self, file: SourceFile, statement: ast.AnnAssign
    ) -> Type | None:
        own_type = self._own_type_at(file, statement)
        annotation = statement.annotation
        if self._is_typing(file, annotation, {"Final", "ClassVar"}):
            return None  # `x: Final = Order()` says nothing about the type
        text = f"{file.text_of(statement.target)}: {file.text_of(annotation)}"
        return _with_hint(
            self._type_of_annotation(file, annotation, own_type),
            f"the type hint `{text}`",
            _place(file, statement),
        )

    def _type_of_receiver_parameter(
        self, file: SourceFile, parameter: Occurrence
    ) -> Type | None:
        """`self` and `cls`, whose type checkers know without a hint; None for any other parameter."""
        method = parameter.scope.node
        if not isinstance(method, _FUNCTION_DEFINITIONS):
            return None
        class_node = self.context.parents.of(file, method)
        positional = [*method.args.posonlyargs, *method.args.args]
        if (
            not isinstance(class_node, ast.ClassDef)
            or not positional
            or positional[0] is not parameter.node
            or self._has_decorator(file, method, {("", "staticmethod")})
        ):
            return None
        if any(
            use.role not in (OccurrenceRole.PARAMETER, OccurrenceRole.READ)
            for use in self.bindings.occurrences_of(parameter.symbol)
        ):
            return NotKnown(
                f"{parameter.node.arg} is assigned again",
                file.location_of_node(parameter.node),
            )
        class_symbol = symbol_of_class(self.context, file, class_node)
        gets_the_class = (
            method.name in METHODS_RECEIVING_THE_CLASS
            or self._has_decorator(file, method, {("", "classmethod")})
        )
        found = Known(frozenset({OneOf(class_symbol, is_the_class=gets_the_class)}))
        family = self.families.family_of(class_symbol)
        gets_what_python_gives = self.families.receives_an_object(
            file, method
        ) or self.families.receives_a_class(file, method)
        if (
            gets_what_python_gives
            and self.families.why_not_understood(family) is None
            and not self.families.why_open(family)
        ):
            return found
        what = f"the class {class_node.name}" if gets_the_class else class_node.name
        article = "" if gets_the_class else "an object of "
        return found.resting_also_on(
            [
                Hint(
                    f"the parameter `{parameter.node.arg}` of {class_node.name}.{method.name}, which type checkers "
                    f"take for {article}{what},",
                    file.location_of_node(parameter.node),
                )
            ]
        )

    def _own_type_at(self, file: SourceFile, node: ast.AST) -> Known | None:
        """What `Self` means there."""
        around = self.context.parents.of(file, node)
        while around is not None:
            if isinstance(around, ast.ClassDef):
                symbol = symbol_of_class(self.context, file, around)
                return Known(frozenset({OneOf(symbol)}))
            around = self.context.parents.of(file, around)
        return None

    # ---- what a target is given ----

    def _given_by(self, file: SourceFile, target: ast.AST) -> Type:
        """What the statement around the target of an assignment, a loop, or the like gives it."""
        statement = self.context.parents.of(file, target)
        unknown = NotKnown(
            "nothing says what is assigned here",
            file.location_of_node(target) if hasattr(target, "lineno") else None,
        )
        if isinstance(target, ast.ExceptHandler):
            is_group = type(statement).__name__ == "TryStar"
            if is_group or target.type is None:
                return unknown
            return self._caught_by(file, target)
        if isinstance(statement, (ast.Tuple, ast.List)):
            if any(isinstance(part, ast.Starred) for part in statement.elts):
                return unknown
            index = statement.elts.index(target)
            return self._each(
                self._given_by(file, statement),
                lambda choice: (
                    (choice.items[index] if index < len(choice.items) else unknown)
                    if choice.has_one_type_for_each_item
                    else self._item_of(choice)
                ),
            )
        if isinstance(statement, ast.Assign) or (
            isinstance(statement, (ast.AnnAssign, newer_syntax.NamedExpr))
            and statement.value is not None
        ):
            return self.type_of(file, statement.value)
        if isinstance(statement, (ast.For, ast.AsyncFor, ast.comprehension)):
            is_async = isinstance(statement, ast.AsyncFor) or getattr(
                statement, "is_async", 0
            )
            method = "__aiter__" if is_async else "__iter__"
            return self._each(
                self.type_of(file, statement.iter),
                lambda choice: self._item_of(choice, method),
            )
        if isinstance(statement, ast.withitem):
            is_async = isinstance(
                self.context.parents.of(file, statement), ast.AsyncWith
            )
            method = "__aenter__" if is_async else "__enter__"
            return self._entered(file, statement.context_expr, method)
        return unknown

    def _caught_by(self, file: SourceFile, handler: ast.ExceptHandler) -> Type:
        caught = handler.type
        classes = caught.elts if isinstance(caught, ast.Tuple) else [caught]
        return _union([self._instance_of_named(file, one) for one in classes])

    def _instance_of_named(self, file: SourceFile, node: ast.expr) -> Type:
        return self._each(self.type_of(file, node), self._instance)

    @staticmethod
    def _instance(choice: OneOf) -> Type:
        if not choice.is_the_class:
            return NotKnown("it is not a class that the tool can follow")
        return Known(frozenset({replace(choice, is_the_class=False)}))

    def _entered(self, file: SourceFile, manager: ast.expr, method: str) -> Type:
        if isinstance(manager, ast.Call):
            functions = self._functions_named_by(file, manager.func)
            if functions and all(
                self._has_decorator(f, function, _DECORATORS_MAKING_A_CONTEXT_MANAGER)
                for f, function in functions
            ):
                return _union(
                    [
                        self._each(
                            self._hinted_result(f, function, None), self._item_of
                        )
                        for f, function in functions
                    ]
                )
        return self._each(
            self.type_of(file, manager),
            lambda choice: self._awaited(self._result_of_method(choice, method)),
        )

    def _awaited(self, found: Type) -> Type:
        """The result of `__aenter__`, which is a coroutine; anything else is itself."""
        if isinstance(found, NotKnown):
            return found
        results = _union(
            [
                choice.items[-1]
                if choice.of_library == _COROUTINE
                else Known(frozenset({choice}))
                for choice in found.choices
            ]
        )
        if isinstance(results, NotKnown):
            return results
        return results.resting_also_on(found.hints)

    # ---- items ----

    def _item_of(self, choice: OneOf, method: str = "__iter__") -> Type:
        """What `for` gives."""
        if choice.is_the_class:
            return NotKnown("the items of a class are not declared")
        if choice.of_workspace is not None:
            return self._each(self._result_of_method(choice, method), self._item_of)
        if choice.of_library == _STR:
            return _library(_STR)
        if choice.has_one_type_for_each_item:
            return _union(choice.items)
        if choice.items and self._is_any(
            choice.of_library,
            _abstract_collection("Iterable"),
            _abstract_collection("AsyncIterable"),
        ):
            return choice.items[0]
        return NotKnown(f"nothing says what the items of {self._describe(choice)} are")

    def _item_at(self, choice: OneOf, index: ast.expr) -> Type:
        if choice.is_the_class:
            return Known(frozenset({choice}))  # `Box[int]`
        if choice.of_workspace is not None:
            return self._result_of_method(choice, "__getitem__")
        if isinstance(index, ast.Slice):
            if choice.has_one_type_for_each_item:
                return NotKnown("a part of a tuple is not followed")
            return Known(frozenset({replace(choice, is_a_new_collection=True)}))
        if self._is_mapping(choice.of_library):
            if len(choice.items) == 2:
                return choice.items[1]
        elif choice.has_one_type_for_each_item:
            if (
                isinstance(index, ast.Constant)
                and isinstance(index.value, int)
                and index.value in range(len(choice.items))
            ):
                return choice.items[index.value]
            return _union(choice.items)
        elif choice.items and self._is_any(
            choice.of_library, _abstract_collection("Sequence"), _DEQUE
        ):
            return choice.items[0]
        return self._item_of(replace(choice, items=()))

    # ---- attributes ----

    def _type_of_attribute(self, file: SourceFile, node: ast.Attribute) -> Type:
        origin = origin_of_expression(self.context, file, node)
        if origin is not None and origin.kind is not SymbolKind.ATTRIBUTE:
            return self._type_of_symbol(origin, file, node)
        [occurrence] = self.bindings.module_of_file(file.path).occurrences_of_node(node)
        name = occurrence.symbol.name
        if occurrence.symbol.kind is not SymbolKind.ATTRIBUTE or (
            occurrence.alternatives
        ):
            return NotKnown(
                f"{node.attr} can be more than one thing", file.location_of_node(node)
            )
        found = self._each(
            self.type_of(file, node.value),
            lambda choice: self._attribute(choice, name),
        )
        if isinstance(found, NotKnown) and found.location is None:
            return replace(found, location=file.location_of_node(node))
        return found

    def _attribute(self, choice: OneOf, name: str) -> Type:
        if choice.of_workspace is None:
            return NotKnown(f"nothing says what .{name} of {self._describe(choice)} is")
        return self._answer((choice, name), lambda: self._find_attribute(choice, name))

    def _find_attribute(self, choice: OneOf, name: str) -> Type:
        class_symbol = choice.of_workspace
        related = self._classes_sharing_attributes(class_symbol)
        declared: list[Type] = []
        given: list[tuple[SourceFile, Occurrence, Type]] = []
        for symbol in related:
            for definition in self.families.definitions[symbol]:
                for binding in self.families.bindings_in_class(definition, name):
                    if binding.role is OccurrenceRole.READ:
                        continue
                    if self._is_member_of_an_enumeration(symbol, binding):
                        return Known(frozenset({OneOf(symbol)}))
                    if binding.role is OccurrenceRole.DEFINITION:
                        replaced = self._where_replaced(
                            class_symbol, name, objects_can_replace_it=False
                        )
                        if isinstance(replaced, NotKnown):
                            return replaced
                        declared.append(
                            self._result_of_property(definition.file, binding, choice)
                        )
                        continue
                    hinted = self._declared_at(definition.file, binding)
                    if hinted is not None:
                        declared.append(hinted)
                    if binding.role is not OccurrenceRole.ANNOTATION_ONLY:
                        value = self._given_by(definition.file, binding.node)
                        given.append((definition.file, binding, value))
        for write in self._attributes_named(name):
            if write.role is not OccurrenceRole.ATTRIBUTE_WRITE:
                continue
            file = self.context.file(write.file)
            owner = self.type_of(file, write.attribute_node.value)
            if isinstance(owner, NotKnown):
                if not declared:
                    given.append((file, write, owner))
                continue
            if not any(one.of_workspace in related for one in owner.choices):
                continue
            hinted = self._declared_at(file, write)
            if hinted is not None:
                declared.append(hinted)
            statement = self.context.parents.of(file, write.node)
            if not isinstance(statement, ast.AnnAssign) or statement.value is not None:
                given.append((file, write, self._given_by(file, write.node)))
        what = f"{class_symbol.name}.{name}"
        if not declared:
            why = self._why_assignments_do_not_tell(class_symbol, name)
            if why is not None:
                return NotKnown(f"{what} has no type hint, and {why}")
        found = self._declared_or_given(what, declared, given)
        if isinstance(found, NotKnown):
            return found
        if any(self._is_descriptor(one) for one in found.choices) and not declared:
            return NotKnown(f"{what} is a descriptor")
        if not declared:
            return found.resting_also_on(
                Hint(
                    f"the assignment of {what}, which is taken to be of {self._describe_all(found)} everywhere,",
                    _location(file, binding),
                )
                for file, binding, _ in given
            )
        return found

    def _where_replaced(
        self, class_symbol: Symbol, name: str, *, objects_can_replace_it: bool = True
    ) -> Type:
        """`NotKnown` where code may give the class, or an object of it, something else than what the class bodies define
        as the name. An object cannot replace a property: assigning it calls its setter.
        """
        question = ("replaced", class_symbol, name, objects_can_replace_it)
        return self._answer(
            question,
            lambda: self._find_where_replaced(
                class_symbol, name, objects_can_replace_it
            ),
        )

    def _find_where_replaced(
        self, class_symbol: Symbol, name: str, objects_can_replace_it: bool
    ) -> Type:
        what = f"{class_symbol.name}.{name}"
        related = self._classes_sharing_attributes(class_symbol)
        for use in self._attributes_named(name):
            if use.role is OccurrenceRole.ATTRIBUTE_READ:
                continue
            file = self.context.file(use.file)
            owner = self.type_of(file, use.attribute_node.value)
            if isinstance(owner, NotKnown) or any(
                choice.of_workspace in related
                and (choice.is_the_class or objects_can_replace_it)
                for choice in owner.choices
            ):
                return NotKnown(
                    f"other code may replace or delete {what}", _location(file, use)
                )
        if name in self._names_set_by_spelling():
            return NotKnown(f"code may replace {what} by its spelling")
        return _NOTHING_YET

    def _classes_sharing_attributes(self, class_symbol: Symbol) -> list[Symbol]:
        """The class, its base classes, and its subclasses, of the workspace."""
        family = self.families.family_of(class_symbol)
        ancestors = [a for a in self._ancestors(class_symbol) if isinstance(a, Symbol)]
        return ancestors + sorted(
            (
                symbol
                for symbol in family
                if symbol not in ancestors and class_symbol in self._ancestors(symbol)
            ),
            key=lambda symbol: (symbol.module, symbol.name),
        )

    def _is_member_of_an_enumeration(self, owner: Symbol, binding: Occurrence) -> bool:
        return binding.role is OccurrenceRole.WRITE and any(
            isinstance(ancestor, StandardObject)
            and self.target.is_subclass(ancestor, _ENUM)
            for ancestor in self._ancestors(owner)
        )

    def _why_assignments_do_not_tell(
        self, class_symbol: Symbol, name: str
    ) -> str | None:
        """Why an attribute without a hint may hold something else than what the code of the workspace assigns."""
        for symbol in self._classes_sharing_attributes(class_symbol):
            if any(b != OBJECT for b in self._bases(symbol) if not isinstance(b, Symbol)):  # fmt: skip
                return f"{symbol.name} has a base class from outside the workspace"
            for definition in self.families.definitions[symbol]:
                scope = self.bindings.module_of_file(
                    definition.file.path
                ).existing_scope_of(definition.node)
                hooks = scope.bound_names & _METHODS_THAT_CONTROL_ATTRIBUTES
                if hooks:
                    return f"{symbol.name} defines {min(hooks)}"
        if name in self._names_set_by_spelling():
            return "code sets it by its spelling"
        return None

    def _names_set_by_spelling(self) -> set[str]:
        key = "names-set-by-spelling-on-any-object"
        if key not in self.context.cache:
            self.context.cache[key] = self._find_names_set_by_spelling()
        return self.context.cache[key]

    def _find_names_set_by_spelling(self) -> set[str]:
        names: set[str] = set()
        for _, call in calls_that_may_be_of(
            self.context, _FUNCTIONS_SETTING_ATTRIBUTES_BY_NAME
        ):
            names.update(keyword.arg for keyword in call.keywords if keyword.arg)
            for argument in call.args:
                if isinstance(argument, ast.Constant) and isinstance(
                    argument.value, str
                ):
                    names.add(argument.value.rpartition(".")[2])
        return names

    def _is_descriptor(self, choice: OneOf) -> bool:
        if choice.of_workspace is None:
            return choice.of_library is not None and self.target.has_attribute(
                choice.of_library, "__get__"
            )
        return any(
            self.families.bindings_in_class(definition, "__get__")
            for ancestor in self._ancestors(choice.of_workspace)
            if isinstance(ancestor, Symbol)
            for definition in self.families.definitions[ancestor]
        )

    def _result_of_property(
        self, file: SourceFile, binding: Occurrence, owner: OneOf
    ) -> Type:
        function = binding.node
        name = binding.symbol.name
        if isinstance(function, _FUNCTION_DEFINITIONS):
            if self._has_decorator(
                file, function, {("", "property"), *_DECORATORS_MAKING_A_PROPERTY}
            ):
                if not owner.is_the_class:
                    return self._hinted_result(file, function, owner)
            elif _is_accessor(function):
                return Known(frozenset())  # `@total.setter`
        return NotKnown(f"{name} is a method or a class", _location(file, binding))

    # ---- calls ----

    def _type_of_call(self, file: SourceFile, call: ast.Call) -> Type:
        class_of_super = self.families.class_of_super(file, call)
        if class_of_super is not None:
            return Known(frozenset({OneOf(class_of_super)}))
        origin = origin_of_expression(self.context, file, call.func)
        if origin is not None and origin.kind in (
            SymbolKind.BUILTIN,
            SymbolKind.EXTERNAL,
        ):
            return self._type_of_library_call(file, call, origin)
        functions = self._functions_named_by(file, call.func)
        if functions:
            return _union([self._hinted_result(f, d, None) for f, d in functions])
        if isinstance(call.func, ast.Attribute) and (
            origin is None or origin.kind is SymbolKind.ATTRIBUTE
        ):
            [occurrence] = self.bindings.module_of_file(file.path).occurrences_of_node(
                call.func
            )
            name = occurrence.symbol.name
            found = self._each(
                self.type_of(file, call.func.value),
                lambda choice: self._result_of_method(choice, name, file, call),
            )
        else:
            found = self._each(
                self.type_of(file, call.func),
                lambda choice: (
                    NotKnown(f"calling {choice.of_workspace.name} may make a class")
                    if choice.of_workspace is not None
                    and choice.is_the_class
                    and self.families.may_create_a_class(call, choice.of_workspace)
                    else self._made_by(choice)
                ),
            )
        if isinstance(found, NotKnown) and found.location is None:
            return replace(found, location=file.location_of_node(call))
        return found

    def _made_by(self, choice: OneOf) -> Type:
        """What calling the class gives."""
        if not choice.is_the_class:
            return NotKnown(f"nothing says what calling {self._describe(choice)} gives")
        if choice.of_workspace is None:
            if choice.of_library in (TYPE, OBJECT, builtin_class("super")):
                return NotKnown("nothing says what class it is")
            return Known(frozenset({OneOf(of_library=choice.of_library)}))
        replaced = self._where_replaced(choice.of_workspace, "__new__")
        if isinstance(replaced, NotKnown):
            return replaced
        name = choice.of_workspace.name
        for ancestor in self._ancestors(choice.of_workspace):
            if ancestor is None or isinstance(ancestor, str):
                if ancestor not in ("Generic", "Protocol", "NamedTuple", "TypedDict"):
                    return NotKnown(
                        f"{name} has a base class that may make other objects"
                    )
                continue
            if not isinstance(ancestor, Symbol):
                continue
            for definition in self.families.definitions[ancestor]:
                if self._may_make_other_objects(definition):
                    return NotKnown(
                        f"calling {name} may give something else than an object of it",
                        definition.location,
                    )
        return Known(frozenset({OneOf(choice.of_workspace)}))

    def _may_make_other_objects(self, definition: ClassDefinition) -> bool:
        node = definition.node
        return (
            bool(self.families.bindings_in_class(definition, "__new__"))
            or any(
                keyword.arg in (None, "metaclass")
                and not self._is_library_object(
                    definition.file, keyword.value, _ABC_META
                )
                for keyword in node.keywords
            )
            or any(
                not self._is_of_the_standard_library(
                    definition.file, d.func if isinstance(d, ast.Call) else d
                )
                for d in node.decorator_list
            )
        )

    def _is_library_object(
        self, file: SourceFile, node: ast.expr, wanted: StandardObject
    ) -> bool:
        origin = origin_of_expression(self.context, file, node)
        return origin is not None and standard_object(self.context, origin) == wanted

    def _is_of_the_standard_library(self, file: SourceFile, node: ast.expr) -> bool:
        origin = origin_of_expression(self.context, file, node)
        return (
            origin is not None
            and origin.kind is SymbolKind.EXTERNAL
            and origin.module.partition(".")[0]
            in {"typing_extensions", *STANDARD_LIBRARY_MODULES}
        )

    def _type_of_library_call(
        self, file: SourceFile, call: ast.Call, origin: Symbol
    ) -> Type:
        unknown = NotKnown(
            f"nothing says what `{_shortened(file.text_of(call))}` gives",
            file.location_of_node(call),
        )
        if origin.module in _TYPING_MODULES:
            if origin.name != "cast" or len(call.args) != 2:
                return unknown
            return _with_hint(
                self._type_of_annotation(
                    file, call.args[0], self._own_type_at(file, call)
                ),
                f"the cast `{_shortened(file.text_of(call))}`",
                file.location_of_node(call),
            )
        if origin.kind is SymbolKind.BUILTIN and call.args:
            first = call.args[0]
            if origin.name in _BUILTINS_COPYING_ITEMS and len(call.args) == 1:
                items = self._each(self.type_of(file, first), self._item_of)
                make = (
                    _new_collection
                    if origin.name in ("list", "set", "sorted")
                    else _library
                )
                return make(_BUILTINS_COPYING_ITEMS[origin.name], items)
            if origin.name == "enumerate":
                items = self._each(self.type_of(file, first), self._item_of)
                pair = OneOf(None, _TUPLE, False, (_library(_INT), items), True)
                return _library(_LIST, Known(frozenset({pair})))
            if origin.name == "next" and len(call.args) == 1:
                return self._each(self.type_of(file, first), self._item_of)
        found = standard_object(self.context, origin)
        if found is not None and found.is_class:
            made = self._made_by(OneOf(of_library=found, is_the_class=True))
            return replace(made, location=file.location_of_node(call)) if isinstance(made, NotKnown) else made  # fmt: skip
        return unknown

    def _functions_named_by(
        self, file: SourceFile, callee: ast.expr
    ) -> list[tuple[SourceFile, ast.FunctionDef | ast.AsyncFunctionDef]]:
        """The functions of a module or a function that the name certainly is one of; empty when it can be anything else."""
        origin = origin_of_expression(self.context, file, callee)
        if (
            origin is None
            or origin.kind is not SymbolKind.BINDING
            or (origin.scope and origin.scope[-1].kind is ScopeKind.CLASS)
            or global_may_be_rebound(self.context, origin)
        ):
            return []
        bindings = self.bindings.binding_occurrences_of(origin)
        if any(not isinstance(b.node, _FUNCTION_DEFINITIONS) for b in bindings):
            return []
        return [(self.context.file(b.file), b.function_node) for b in bindings]

    def _result_of_method(
        self,
        choice: OneOf,
        name: str,
        file: SourceFile | None = None,
        call: ast.Call | None = None,
    ) -> Type:
        if choice.of_workspace is None:
            return self._result_of_library_method(choice, name, file, call)
        found = [
            (definition, binding)
            for symbol in self._classes_sharing_attributes(choice.of_workspace)
            for definition in self.families.definitions[symbol]
            for binding in self.families.bindings_in_class(definition, name)
            if binding.role is not OccurrenceRole.READ
        ]
        if not found:
            return NotKnown(
                f"{choice.of_workspace.name} does not define {name} in the workspace"
            )
        ancestors = self._ancestors(choice.of_workspace)
        if any(b not in (OBJECT, None) for b in ancestors if not isinstance(b, Symbol)) and not any(definition.symbol in ancestors for definition, _ in found):  # fmt: skip
            return NotKnown(
                f"{name} of {choice.of_workspace.name} may be that of a base class from outside the workspace"
            )
        if any(not isinstance(b.node, _FUNCTION_DEFINITIONS) for _, b in found):
            return NotKnown(f"{choice.of_workspace.name}.{name} is not only a method")
        replaced = self._where_replaced(choice.of_workspace, name)
        if isinstance(replaced, NotKnown):
            return replaced
        return _union(
            [self._hinted_result(d.file, b.function_node, choice) for d, b in found]
        )

    def _result_of_library_method(
        self,
        choice: OneOf,
        name: str,
        file: SourceFile | None,
        call: ast.Call | None,
    ) -> Type:
        unknown = NotKnown(f"nothing says what .{name}() of {self._describe(choice)} gives")  # fmt: skip
        if choice.is_the_class or not choice.items or file is None or call is None:
            return unknown
        if name == "copy" and not call.args:
            return Known(frozenset({replace(choice, is_a_new_collection=True)}))
        if self._is_mapping(choice.of_library) and len(choice.items) == 2:
            key, value = choice.items
            if name == "values":
                return _library(_LIST, value)
            if name == "keys":
                return _library(_LIST, key)
            if name == "items":
                pair = OneOf(None, _TUPLE, False, choice.items, True)
                return _library(_LIST, Known(frozenset({pair})))
            if name in ("get", "pop", "setdefault"):
                others = [self.type_of(file, argument) for argument in call.args[1:]]
                return _union([value, Known(frozenset({_NONE})), *others])
            return unknown
        if name == "pop" and self._is_any(choice.of_library, _LIST, _SET, _DEQUE):
            return choice.items[0]
        return unknown

    def _hinted_result(
        self,
        file: SourceFile,
        function: ast.FunctionDef | ast.AsyncFunctionDef,
        owner: OneOf | None,
    ) -> Type:
        return self._answer(
            (function, owner), lambda: self._find_hinted_result(file, function, owner)
        )

    def _find_hinted_result(
        self,
        file: SourceFile,
        function: ast.FunctionDef | ast.AsyncFunctionDef,
        owner: OneOf | None,
    ) -> Type:
        place = file.location_of_node(function)
        if function.returns is None:
            return NotKnown(
                f"{function.name} has no type hint for what it returns", place
            )
        for decorator in function.decorator_list:
            if not self._keeps_the_result(file, decorator):
                return NotKnown(
                    f"{function.name} has the decorator {file.text_of(decorator)}, which may give something else",
                    file.location_of_node(decorator),
                )
        own_type = (
            self._own_type_at(file, function)
            if owner is None
            else Known(frozenset({replace(owner, is_the_class=False)}))
        )
        found = _with_hint(
            self._type_of_annotation(file, function.returns, own_type),
            f"the type hint `-> {file.text_of(function.returns)}` of {function.name}",
            _place(file, function.returns),
        )
        if isinstance(found, NotKnown):
            return found
        if not _is_generator(function):
            for returned in _statements_of(function, ast.Return):
                if returned.value is not None and self._contradict(
                    found, self.type_of(file, returned.value)
                ):
                    return NotKnown(
                        f"the type hint of {function.name} says that it returns {self._describe_all(found)}, and it "
                        "returns something else",
                        file.location_of_node(returned),
                    )
            if isinstance(function, ast.AsyncFunctionDef):
                return _library(_COROUTINE, found)
        return found

    def _keeps_the_result(self, file: SourceFile, decorator: ast.expr) -> bool:
        return self._is_one_of(
            file,
            decorator,
            {
                ("", "classmethod"),
                ("", "property"),
                ("", "staticmethod"),
                *_DECORATORS_KEEPING_THE_RESULT,
                *_DECORATORS_MAKING_A_PROPERTY,
                *_DECORATORS_MAKING_A_CONTEXT_MANAGER,
            },
        )

    def _has_decorator(
        self,
        file: SourceFile,
        function: ast.FunctionDef | ast.AsyncFunctionDef,
        names: set[tuple[str, str]],
    ) -> bool:
        return any(self._is_one_of(file, d, names) for d in function.decorator_list)

    def _is_one_of(
        self, file: SourceFile, decorator: ast.expr, names: set[tuple[str, str]]
    ) -> bool:
        """With the module "" for a builtin."""
        if isinstance(decorator, ast.Call):
            decorator = decorator.func
        origin = origin_of_expression(self.context, file, decorator)
        if origin is None:
            return False
        if origin.kind is SymbolKind.BUILTIN:
            return ("", origin.name) in names
        return (
            origin.kind is SymbolKind.EXTERNAL and (origin.module, origin.name) in names
        )

    # ---- annotations ----

    def _is_typing(self, file: SourceFile, node: ast.expr, names: set[str]) -> bool:
        origin = origin_of_expression(self.context, file, node)
        return (
            origin is not None
            and origin.kind is SymbolKind.EXTERNAL
            and origin.module in _TYPING_MODULES
            and origin.name in names
        )

    def _type_of_annotation(
        self, file: SourceFile, annotation: ast.expr, own_type: Known | None
    ) -> Type:
        return _Annotation(self, file, annotation, own_type).type()

    # ---- type tests ----

    def _narrowed(
        self, file: SourceFile, node: ast.Name, use: Occurrence, found: Type
    ) -> Type:
        """What the variable is after the tests around it and before it, such as `isinstance(order, Order)`."""
        writes = [
            o
            for o in self.bindings.occurrences_of(use.symbol)
            if o.role not in (OccurrenceRole.READ, OccurrenceRole.PARAMETER)
        ]
        if self._other_modules_may_set(use.symbol):
            return found
        for test, is_true, region in self._tests_before(file, node):
            start, end = region
            for tested, is_an_instance, call in self._classes_tested(
                file, test, use.symbol, is_true
            ):
                if any(
                    write.scope is not use.scope or start <= write.start_offset < end
                    for write in writes
                ):
                    continue
                found = self._after_test(file, found, tested, is_an_instance, call)
        return found

    def _after_test(
        self,
        file: SourceFile,
        found: Type,
        tested: Type,
        is_an_instance: bool,
        call: ast.Call,
    ) -> Type:
        if isinstance(tested, NotKnown):
            return found
        if not is_an_instance:
            if isinstance(found, NotKnown):
                return found
            left = frozenset(
                choice
                for choice in found.choices
                if not any(self._is_a(choice, one) for one in tested.choices)
            )
            return Known(left, found.hints)
        if isinstance(found, Known):
            if any(
                not any(self._may_be_given(one, choice) for choice in found.choices)
                for one in tested.choices
            ):
                return NotKnown(
                    "a type hint and a type test contradict each other",
                    file.location_of_node(call),
                )
            already = all(
                choice == _NONE
                or any(self._is_a(choice, one) for one in tested.choices)
                for choice in found.choices
            )
            if already:
                return Known(found.choices - {_NONE}, found.hints)
        return tested.resting_also_on(
            [
                Hint(
                    f"the type test `{_shortened(file.text_of(call))}`",
                    file.location_of_node(call),
                )
            ]
        )

    def _is_a(self, choice: OneOf, tested: OneOf) -> bool:
        if choice.is_the_class:
            return False
        if choice.of_workspace is not None:
            return self._is_subclass(choice.of_workspace, tested)
        return tested.of_library is not None and self._is_any(
            choice.of_library, tested.of_library
        )

    def _is_any(self, found: StandardObject | None, *of: StandardObject) -> bool:
        """Whether the class is, or is based on, one of these."""
        return found is not None and any(
            self.target.is_subclass(found, one) for one in of
        )

    def _is_mapping(self, found: StandardObject | None) -> bool:
        return self._is_any(found, _abstract_collection("Mapping"))

    def _tests_before(
        self, file: SourceFile, node: ast.AST
    ) -> Iterator[tuple[ast.expr, bool, tuple[int, int]]]:
        """Each condition that decided that the node runs, what it was, and where an assignment would undo that; the
        outermost first.
        """
        found: list[tuple[ast.expr, bool, tuple[int, int]]] = []
        child, parent = node, self.context.parents.of(file, node)
        while parent is not None and not isinstance(
            parent, (*_FUNCTION_DEFINITIONS, ast.Lambda, ast.ClassDef, ast.Module)
        ):
            here: list[tuple[ast.expr, bool, tuple[int, int]]] = []
            whole = (file.start_offset(parent), file.end_offset(parent)) if hasattr(parent, "lineno") else (0, 0)  # fmt: skip
            if isinstance(parent, (ast.If, ast.While)):
                if child in parent.body:
                    here.append((parent.test, True, whole))
                elif child in parent.orelse and isinstance(parent, ast.If):
                    here.append((parent.test, False, whole))
            elif isinstance(parent, ast.IfExp) and child is not parent.test:
                here.append((parent.test, child is parent.body, whole))
            elif isinstance(parent, ast.BoolOp):
                is_and = isinstance(parent.op, ast.And)
                before = parent.values[: parent.values.index(child)]
                here.extend((value, is_and, whole) for value in before)
            elif isinstance(
                parent, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
            ) and not isinstance(child, ast.comprehension):
                item = (file.start_offset(child), file.end_offset(child))
                here.extend(
                    (condition, True, item)
                    for generator in parent.generators
                    for condition in generator.ifs
                )
            here.extend(self._guards_before(file, child, parent))
            found = here + found
            child, parent = parent, self.context.parents.of(file, parent)
        if parent is not None:
            found = [*self._guards_before(file, child, parent), *found]
        yield from found

    @staticmethod
    def _guards_before(
        file: SourceFile, child: ast.AST, parent: ast.AST
    ) -> Iterator[tuple[ast.expr, bool, tuple[int, int]]]:
        """`assert isinstance(order, Order)`, and `if not isinstance(order, Order): return`, earlier in the block."""
        for field in ("body", "orelse", "finalbody"):
            block = getattr(parent, field, None)
            if not isinstance(block, list) or child not in block:
                continue
            end = file.end_offset(block[-1])
            for statement in block[: block.index(child)]:
                region = (file.end_offset(statement), end)
                if isinstance(statement, ast.Assert):
                    yield statement.test, True, region
                elif (
                    isinstance(statement, ast.If)
                    and not statement.orelse
                    and isinstance(
                        statement.body[-1],
                        (ast.Return, ast.Raise, ast.Continue, ast.Break),
                    )
                ):
                    yield statement.test, False, region

    def _classes_tested(
        self, file: SourceFile, test: ast.expr, variable: Symbol, is_true: bool
    ) -> Iterator[tuple[Type, bool, ast.Call]]:
        """What a condition that is or is not true says about the variable."""
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            yield from self._classes_tested(file, test.operand, variable, not is_true)
        elif isinstance(test, ast.BoolOp):
            if isinstance(test.op, ast.And) is is_true:
                for value in test.values:
                    yield from self._classes_tested(file, value, variable, is_true)
        elif (
            isinstance(test, ast.Call)
            and len(test.args) == 2
            and not test.keywords
            and self._is_one_of(file, test, {("", "isinstance")})
            and isinstance(test.args[0], ast.Name)
            and any(
                o.symbol == variable
                for o in self.bindings.module_of_file(file.path).occurrences_of_node(
                    test.args[0]
                )
            )
        ):
            classes = test.args[1]
            named = classes.elts if isinstance(classes, ast.Tuple) else [classes]
            tested = _union([self._instance_of_named(file, one) for one in named])
            if isinstance(tested, Known) and any(
                self._decides_what_its_objects_are(one) for one in tested.choices
            ):
                return
            yield tested, is_true, test

    def _decides_what_its_objects_are(self, choice: OneOf) -> bool:
        """Whether a metaclass of the workspace may have `__instancecheck__`."""
        return choice.of_workspace is not None and any(
            keyword.arg in (None, "metaclass")
            and not self._is_library_object(definition.file, keyword.value, _ABC_META)
            for ancestor in self._ancestors(choice.of_workspace)
            if isinstance(ancestor, Symbol)
            for definition in self.families.definitions[ancestor]
            for keyword in definition.node.keywords
        )


class _Annotation:
    """What an annotation means, also when it is a string."""

    def __init__(
        self,
        hints: TypeHints,
        file: SourceFile,
        annotation: ast.expr,
        own_type: Known | None,
    ) -> None:
        self.hints = hints
        self.context = hints.context
        self.file = file
        self.annotation = annotation
        self.own_type = own_type
        self.aliases: list[Symbol] = []

    def type(self) -> Type:
        return self._type(self.annotation, None)

    def _unknown(
        self, node: ast.expr, string: ast.Constant | None, why: str
    ) -> NotKnown:
        text = self.file.text_of(node) if string is None else string.value
        return NotKnown(
            f"the type hint {_shortened(text)} {why}",
            self.file.location_of_node(self.annotation),
        )

    def _type(self, node: ast.expr, string: ast.Constant | None) -> Type:
        """`string` is the string that holds the node, whose names the semantic model does not have."""
        if isinstance(node, ast.Constant):
            if node.value is None:
                return Known(frozenset({_NONE}))
            if isinstance(node.value, str):
                try:
                    inner = syntax_trees.parse(node.value.strip(), mode="eval").body
                except (SyntaxError, ValueError):
                    return self._unknown(node, string, "is not a type")
                return self._type(inner, string or node)
            return self._unknown(node, string, "is not a type")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return _union([self._type(n, string) for n in (node.left, node.right)])
        if isinstance(node, ast.Subscript):
            return self._subscript(node, string)
        if isinstance(node, (ast.Name, ast.Attribute)):
            return self._named(node, string)
        return self._unknown(node, string, "is not one that the tool understands")

    def _subscript(self, node: ast.Subscript, string: ast.Constant | None) -> Type:
        origin = self._origin(node.value, string)
        arguments = _arguments(node)
        if origin is None:
            return self._unknown(
                node, string, "does not name a class that the tool can follow"
            )
        if origin in self.hints.families.definitions:
            return Known(frozenset({OneOf(origin)}))
        name = origin.name
        if not arguments and name not in ("tuple", "Tuple"):  # `type[()]`
            return self._unknown(node, string, "is not a type")
        if origin.kind is SymbolKind.EXTERNAL and origin.module in _TYPING_MODULES:
            if name == "Optional":
                none = Known(frozenset({_NONE}))
                return _union([self._type(arguments[0], string), none])
            if name == "Union":
                return _union([self._type(a, string) for a in arguments])
            if name in _WRAPPERS_AROUND_A_TYPE:
                return self._type(arguments[0], string)
            if name == "Literal":
                if all(isinstance(a, ast.Constant) for a in arguments):
                    return _union(
                        [_library(_class_of_constant(a.value)) for a in arguments]
                    )
                return self._unknown(
                    node, string, "is not one that the tool understands"
                )
        if (origin.kind is SymbolKind.BUILTIN and name == "type") or (
            origin.module in _TYPING_MODULES and name == "Type"
        ):
            return self.hints._each(
                self._type(arguments[0], string),
                lambda choice: Known(frozenset({replace(choice, is_the_class=True)})),
            )
        found = self._library_class(origin)
        if found is None:
            return self._unknown(node, string, self._why_it_says_nothing(origin))
        items = [self._type(a, string) for a in arguments if not _is_ellipsis(a)]
        is_fixed = found == _TUPLE and not any(_is_ellipsis(a) for a in arguments)
        if found in _CLASSES_WHOSE_FIRST_TYPE_IS_THAT_OF_THE_ITEMS:
            items = items[:1]
        elif found == _COUNTER:
            items = [*items[:1], _library(_INT)]
        return Known(
            frozenset({OneOf(None, found, False, tuple(items), is_fixed)}),
        )

    def _named(self, node: ast.expr, string: ast.Constant | None) -> Type:
        origin = self._origin(node, string)
        if origin is None:
            return self._unknown(
                node, string, "does not name a class that the tool can follow"
            )
        if origin in self.hints.families.definitions:
            return Known(frozenset({OneOf(origin)}))
        if (
            origin.kind is SymbolKind.EXTERNAL
            and origin.module in _TYPING_MODULES
            and origin.name == "Self"
        ):
            return self.own_type or self._unknown(node, string, "is not inside a class")
        if origin.kind is SymbolKind.BINDING:
            return self._alias(node, string, origin)
        found = self._library_class(origin)
        if found is None:
            return self._unknown(node, string, self._why_it_says_nothing(origin))
        accepted = [found, *_ALSO_ACCEPTED_FOR.get(found, ())]
        return _union([_library(one) for one in accepted])

    def _why_it_says_nothing(self, origin: Symbol) -> str:
        if origin.module.partition(".")[0] in STANDARD_LIBRARY_MODULES | (
            _TYPING_MODULES
        ):
            return "does not say of which class the object is"
        return "is from a package that the tool does not look into"

    def _library_class(self, origin: Symbol) -> StandardObject | None:
        if origin.kind is SymbolKind.EXTERNAL and origin.module in _TYPING_MODULES:
            if origin.name in _ABSTRACT_COLLECTIONS:
                return self.hints.target.standard_object(
                    "collections.abc", _ABSTRACT_COLLECTIONS[origin.name]
                )
            if origin.name in _CLASSES_THAT_TYPING_NAMES:
                return _CLASSES_THAT_TYPING_NAMES[origin.name]
            if origin.name not in ("BinaryIO", "IO", "TextIO"):
                return None
            origin = Symbol(SymbolKind.EXTERNAL, "typing", (), origin.name)
        found = standard_object(self.context, origin)
        return found if found is not None and found.is_class else None

    def _alias(
        self, node: ast.expr, string: ast.Constant | None, alias: Symbol
    ) -> Type:
        """`Orders = list[Order]`, but not `T = TypeVar("T")`."""
        bindings = self.hints.bindings.binding_occurrences_of(alias)
        if (
            len(bindings) == 1
            and alias not in self.aliases
            and not alias.scope
            and not global_may_be_rebound(self.context, alias)
        ):
            file = self.context.file(bindings[0].file)
            target = bindings[0].node
            statement = (
                target
                if type(target).__name__ == "TypeAlias"
                else self.context.parents.of(file, target)
            )
            value = getattr(statement, "value", None)
            if isinstance(value, (ast.Name, ast.Attribute, ast.Subscript, ast.BinOp)):
                other = _Annotation(self.hints, file, value, None)
                other.aliases = [*self.aliases, alias]
                return other.type()
        return self._unknown(node, string, "is a type variable, or a type that the tool does not follow")  # fmt: skip

    # ---- names in strings ----

    def _origin(self, node: ast.expr, string: ast.Constant | None) -> Symbol | None:
        if string is None:
            return origin_of_expression(self.context, self.file, node)
        meanings = self.hints.bindings.meanings
        if isinstance(node, ast.Name):
            return self._origin_of_name_in_string(node.id, string)
        if not isinstance(node, ast.Attribute):
            return None
        owner = self._origin(node.value, string)
        if owner is None:
            return None
        if owner.kind is SymbolKind.MODULE:
            return meanings.of_member(
                owner.module, node.attr, self.file, self.file.start_offset(string)
            ).certain
        if owner.kind is SymbolKind.EXTERNAL:
            path = f"{owner.name}.{node.attr}".lstrip(".")
            return meanings.member_outside_the_workspace(owner.module, path)
        return None

    def _origin_of_name_in_string(
        self, name: str, string: ast.Constant
    ) -> Symbol | None:
        module = self.hints.bindings.module_of_file(self.file.path)
        around = self.context.parents.of(self.file, string)
        while around is not None and around is not self.file.tree:
            scope = module.scope_of(around)
            type_parameters = getattr(around, "type_params", None) or []
            if (scope is not None and name in scope.bound_names) or any(
                parameter.name == name for parameter in type_parameters
            ):
                return None
            around = self.context.parents.of(self.file, around)
        meanings = self.hints.bindings.meanings
        if name in module.module_level_names:
            symbol = Symbol(SymbolKind.BINDING, self.file.module_key, (), name)
            return meanings.of_symbol(symbol).certain
        builtin = Symbol(SymbolKind.BUILTIN, "", (), name)
        return builtin if standard_object(self.context, builtin) is not None else None


# ---- syntax ----


def _with_hint(found: Type, text: str, location: Location) -> Type:
    if isinstance(found, NotKnown):
        return found
    return found.resting_also_on([Hint(text, location)])


def _place(file: SourceFile, node: ast.AST) -> Location:
    return file.location_of_node(node)


def _location(file: SourceFile, occurrence: Occurrence) -> Location:
    return file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)


def _shortened(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= 60 else f"{line[:57]}..."


def _without_subscript(node: ast.expr) -> ast.expr:
    return node.value if isinstance(node, ast.Subscript) else node


def _arguments(node: ast.Subscript) -> list[ast.expr]:
    inner = node.slice
    if type(inner).__name__ == "Index":  # before Python 3.9
        inner = inner.value
    return inner.elts if isinstance(inner, ast.Tuple) else [inner]


def _is_ellipsis(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is Ellipsis


def _is_accessor(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        isinstance(d, ast.Attribute) and d.attr in ("setter", "deleter")
        for d in function.decorator_list
    )


def _default_of(function: ast.AST, parameter: ast.arg) -> ast.expr | None:
    arguments = getattr(function, "args", None)
    if arguments is None:
        return None
    positional = [*arguments.posonlyargs, *arguments.args]
    pairs = [
        *zip(reversed(positional), reversed(arguments.defaults)),
        *zip(arguments.kwonlyargs, arguments.kw_defaults),
    ]
    return next((default for p, default in pairs if p is parameter), None)


def _statements_of(function: ast.AST, *kinds: type) -> Iterator[Any]:
    """Those of the function itself, not of functions in it."""
    pending = list(ast.iter_child_nodes(function))
    while pending:
        node = pending.pop()
        if isinstance(node, kinds):
            yield node
        if not isinstance(node, (*_FUNCTION_DEFINITIONS, ast.Lambda, ast.ClassDef)):
            pending.extend(ast.iter_child_nodes(node))


def _is_generator(function: ast.AST) -> bool:
    return any(True for _ in _statements_of(function, ast.Yield, ast.YieldFrom))
