"""Finds every use of functions, classes, and lists of Python, such as `builtins.getattr` or `sys.path`, however the
program reaches them: see `NameMeanings.uses_of`.

It reads the workspace once. From each name it follows the attributes after it, and notes each path outside the
workspace that this can be. A module that is used as a value may be anywhere afterwards. So such a use counts for a
member when the workspace spells the name of the member on an object that is not known, or in a string. A name that is
computed at run time is a limitation (see docs/limitations.md).
"""

from __future__ import annotations

import ast
import functools
import importlib
import types
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from riktigrefactor.module_attributes import attributes_reaching_the_namespace
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.standard_library import (
    MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED,
    STANDARD_LIBRARY_MODULES,
)
from riktigrefactor.workspace import SourceFile

if TYPE_CHECKING:
    from riktigrefactor.name_meanings import Meaning, NameMeanings
    from riktigrefactor.protocol import Location
    from riktigrefactor.semantics import Symbol

_ANY_OBJECT = "*."
_FUNCTIONS_TAKING_A_LITERAL_NAME = {
    "builtins.delattr",
    "builtins.getattr",
    "builtins.setattr",
}
_METHODS_REPLACING_A_MEMBER = {"*.delattr", "*.object", "*.setattr"}
"""Of pytest's `monkeypatch`, and `mock.patch.object`."""
_BUILTINS_THAT_KEEP_NO_ARGUMENT = {
    "builtins.bool",
    "builtins.dir",
    "builtins.hasattr",
    "builtins.id",
    "builtins.isinstance",
    "builtins.print",
    "builtins.repr",
    "builtins.str",
    "builtins.type",
}
_FUNCTIONS_GIVING_A_MODULE = {
    "builtins.__import__",
    "importlib.__import__",
    "importlib.import_module",
}


class SuspectPaths:
    """What may make a change unsafe, by dotted paths such as `builtins.getattr` and `sys.path`.

    `*.getmembers` is an attribute with that name of any object that is not known, a member of another package, or a name
    that nothing visibly binds.
    """

    def __init__(self, *paths: str) -> None:
        self.paths = tuple(sorted(set(paths)))


@dataclass(frozen=True)
class Use:
    path: str
    """The one of the suspect paths that it may be."""
    file: SourceFile
    node: ast.expr | ast.alias
    call: ast.Call | None
    """The call of it. With None, it is used in another way, and any code may then do what it does."""
    is_of_its_module: bool = False
    """The node is the module that holds it, used as a value, and the workspace spells the name of the member."""

    @property
    def is_of_an_unknown_object(self) -> bool:
        return self.path.startswith(_ANY_OBJECT)

    @property
    def location(self) -> Location:
        return self.file.location_of_node(self.node)

    @property
    def description(self) -> str:
        """The name of what it may be, with how it is written if that is another name."""
        name = self.path
        for prefix in (_ANY_OBJECT, "builtins."):
            if name.startswith(prefix):
                name = name[len(prefix) :]
        spelled = (
            self.node.name
            if isinstance(self.node, ast.alias)
            else self.file.text_of(self.node)
        )
        is_spelled_alike = spelled.rpartition(".")[2] == name.rpartition(".")[2]
        return name if is_spelled_alike else f"{name}, written {spelled},"


@dataclass(frozen=True)
class _Value:
    """What an expression can be."""

    paths: frozenset[str]
    """Outside the workspace."""
    modules: frozenset[str]
    """Of the workspace."""
    can_be_another: bool

    def leads_outside(self) -> bool:
        return bool(self.paths or self.modules)


@dataclass(frozen=True)
class _Place:
    file: SourceFile
    node: ast.expr | ast.alias


class UsesOfPaths:
    def __init__(self, meanings: NameMeanings) -> None:
        self._meanings = meanings
        self._places: dict[str, dict[int, _Place]] = {}
        """By the path; those of a place are by the identity of its node."""
        self._escapes: dict[str, list[_Place]] = {}
        """Where a path is used as a value."""
        self._escapes_of_workspace_modules: dict[str, list[_Place]] = {}
        self._call_of: dict[int, ast.Call] = {}
        """Of the callee, by its identity, as in the following."""
        self._attribute_of: dict[int, ast.Attribute] = {}
        self._subscript_of: dict[int, ast.Subscript] = {}
        self._call_with_first_argument: dict[int, ast.Call] = {}
        self._only_looked_at: set[int] = set()
        """The operands of tests and of `is`, and whole statements."""
        self._names_of_functions: set[str] = set()
        self._attributes: list[_Place] = []
        self._unbound_names: dict[str, list[_Place]] = {}
        self._attributes_of_known_objects: set[int] = set()
        self._values_of_symbols: dict[tuple[str, Symbol], _Value] = {}
        names = [
            place
            for file in meanings.workspace.files.values()
            for place in self._read(file)
        ]
        for place in names:
            value = self._value_of_name(place)
            if value.leads_outside():
                self._follow(place, value)
        self._words_of_strings_if_read: frozenset[str] | None = None
        self._answers: dict[SuspectPaths, list[Use]] = {}
        self._attributes_of_unknown_objects: dict[str, list[_Place]] = {}
        for place in self._attributes:
            if id(place.node) not in self._attributes_of_known_objects:
                assert isinstance(place.node, ast.Attribute)
                self._attributes_of_unknown_objects.setdefault(
                    place.node.attr, []
                ).append(place)
        self._follow_escaped_modules()

    # ---- reading the workspace ----

    def _read(self, file: SourceFile) -> list[_Place]:
        """Every name that is read, and every import into a class body, which makes an attribute of the class."""
        names: list[_Place] = []
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Name):
                if isinstance(node.ctx, ast.Load):
                    names.append(_Place(file, node))
            elif isinstance(node, ast.Attribute):
                self._attribute_of[id(node.value)] = node
                self._attributes.append(_Place(file, node))
            elif isinstance(node, ast.Call):
                self._call_of[id(node.func)] = node
                if node.args:
                    self._call_with_first_argument[id(node.args[0])] = node
                    self._note_path_in_a_string(file, node.args[0])
            elif isinstance(node, ast.Subscript):
                self._subscript_of[id(node.value)] = node
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._names_of_functions.add(node.name)
            elif isinstance(node, ast.alias):
                names += [
                    _Place(file, node)
                    for occurrence in self._meanings.occurrences_of_node(
                        file.path, node
                    )
                    if occurrence.role == "import-binding"
                    and occurrence.scope.kind == "class"
                ]
            elif isinstance(node, ast.Compare):
                if all(isinstance(op, (ast.Is, ast.IsNot)) for op in node.ops):
                    self._only_looked_at.update(map(id, [node.left, *node.comparators]))
            elif isinstance(node, (ast.If, ast.While, ast.IfExp, ast.Assert)):
                self._only_looked_at.add(id(node.test))
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                self._only_looked_at.add(id(node.operand))
            elif isinstance(node, ast.Expr):
                self._only_looked_at.add(id(node.value))
        return names

    def _note_path_in_a_string(self, file: SourceFile, argument: ast.expr) -> None:
        """`mock.patch("sys.path", ["lib"])`, which changes it."""
        if not (isinstance(argument, ast.Constant) and isinstance(argument.value, str)):
            return
        path = argument.value
        if "." in path and _is_of_python(path):
            self._places.setdefault(path, {})[id(argument)] = _Place(file, argument)

    def _value_of_name(self, place: _Place) -> _Value:
        occurrences = [
            occurrence
            for occurrence in self._meanings.occurrences_of_node(
                place.file.path, place.node
            )
            if isinstance(place.node, ast.Name) or occurrence.role == "import-binding"
        ]
        if len(occurrences) != 1:
            return _NOTHING_KNOWN
        [occurrence] = occurrences
        if occurrence.symbol.kind == "unresolved-name":
            self._unbound_names.setdefault(occurrence.symbol.name, []).append(place)
        if occurrence.alternatives:
            return self._value(self._meanings.of_name(occurrence))
        key = (place.file.path, occurrence.symbol)
        if key not in self._values_of_symbols:
            self._values_of_symbols[key] = self._value(
                self._meanings.of_name(occurrence)
            )
        return self._values_of_symbols[key]

    def _value(self, meaning: Meaning) -> _Value:
        paths: set[str] = set()
        modules: set[str] = set()
        can_be_another = meaning.is_open
        for symbol in meaning.possible:
            if symbol.kind == "builtin":
                paths.add(f"builtins.{symbol.name}")
            elif symbol.kind == "external":
                paths |= _names_of_path(f"{symbol.module}.{symbol.name}".rstrip("."))
            elif symbol.kind == "module":
                modules.add(symbol.module)
            elif self._meanings.is_the_builtins_module(symbol):
                paths.add("builtins")
            else:
                can_be_another = True
        if not (paths or modules):
            return _NOTHING_KNOWN if can_be_another else _NOTHING
        return _Value(frozenset(paths), frozenset(modules), can_be_another)

    # ---- following the attributes after a name ----

    def _follow(self, place: _Place, value: _Value) -> None:
        while value.leads_outside():
            self._note(place, value)
            read = self._member_read_from(place, value)
            if read is None:
                return
            next_place, name = read
            if not value.can_be_another:
                self._attributes_of_known_objects.add(id(next_place.node))
            value = self._member(place, value, name)
            place = next_place

    def _member_read_from(
        self, place: _Place, value: _Value
    ) -> tuple[_Place, str] | None:
        """`module.name`, `getattr(module, "name")`, or `mock.patch.object(module, "name", ...)`."""
        attribute = self._attribute_of.get(id(place.node))
        if attribute is not None:
            return _Place(place.file, attribute), attribute.attr
        call = self._call_with_first_argument.get(id(place.node))
        if call is None or len(call.args) < 2:
            return None
        name = call.args[1]
        if not (isinstance(name, ast.Constant) and isinstance(name.value, str)):
            return None
        is_method = (
            isinstance(call.func, ast.Attribute)
            and _ANY_OBJECT + call.func.attr in _METHODS_REPLACING_A_MEMBER
            and call.func.attr not in self._names_of_functions
        )
        if is_method or self._is_certainly(
            place.file, call.func, _FUNCTIONS_TAKING_A_LITERAL_NAME
        ):
            return _Place(place.file, call), name.value
        return None

    def _is_certainly(
        self, file: SourceFile, function: ast.expr, paths: set[str]
    ) -> bool:
        certain = self._meanings.of_expression(file, function).certain
        return (
            certain is not None
            and certain.kind in ("builtin", "external")
            and f"{certain.module or 'builtins'}.{certain.name}" in paths
        )

    def _member(self, reader: _Place, value: _Value, name: str) -> _Value:
        paths = {
            longer
            for path in value.paths
            for longer in _names_of_path(f"{path}.{name}")
        }
        modules: set[str] = set()
        can_be_another = value.can_be_another
        for module in value.modules:
            member = self._value(
                self._meanings.of_member(
                    module, name, reader.file, reader.file.start_offset(reader.node)
                )
            )
            paths |= member.paths
            modules |= member.modules
            can_be_another |= member.can_be_another
        return _Value(frozenset(paths), frozenset(modules), can_be_another)

    def _note(self, place: _Place, value: _Value) -> None:
        for path in value.paths:
            places = self._places.setdefault(path, {})
            if id(place.node) in places:
                continue
            places[id(place.node)] = place
            self._follow_what_a_string_names(place, path)
        if self._keeps_its_value_here(place, value):
            return
        for path in value.paths:
            self._escapes.setdefault(path, []).append(place)
        for module in value.modules:
            self._escapes_of_workspace_modules.setdefault(module, []).append(place)

    def _keeps_its_value_here(self, place: _Place, value: _Value) -> bool:
        """Whether nothing gets the value: `module.name`, `hasattr(module, name)`, `if module is None`."""
        attribute = self._attribute_of.get(id(place.node))
        if attribute is not None:
            return not (
                isinstance(attribute.ctx, ast.Load)
                and attribute.attr in attributes_reaching_the_namespace()
            )
        if (
            id(place.node) in self._only_looked_at
            or id(place.node) in self._call_of  # a module cannot be called
            or self._member_read_from(place, value) is not None
        ):
            return True
        call = self._call_with_first_argument.get(id(place.node))
        if call is None:
            return False
        only_reloads = id(call) in self._only_looked_at and self._is_certainly(
            place.file, call.func, {"importlib.reload"}
        )
        return only_reloads or self._is_certainly(
            place.file, call.func, _BUILTINS_THAT_KEEP_NO_ARGUMENT
        )

    def _follow_what_a_string_names(self, place: _Place, path: str) -> None:
        """`import_module("inspect")`, `__import__("sys")`, `sys.modules["builtins"]`, and `globals()["sys"]`."""
        call = self._call_of.get(id(place.node))
        found: ast.expr | None = None
        name: ast.expr | None = None
        if path in _FUNCTIONS_GIVING_A_MODULE and call is not None and call.args:
            found, name = call, call.args[0]
        elif path in ("sys.modules", "builtins.globals"):
            namespace = place.node if path == "sys.modules" else call
            found = subscript = self._subscript_of.get(id(namespace))
            name = None if subscript is None else subscript.slice
        if (
            found is None
            or not isinstance(name, ast.Constant)
            or not isinstance(name.value, str)
        ):
            return
        found_place = _Place(place.file, found)
        if path == "builtins.globals":
            own_module = frozenset({place.file.module_key})
            value = self._member(
                found_place, _Value(frozenset(), own_module, True), name.value
            )
            self._follow(found_place, value)
            return
        names = {name.value}
        if path.endswith(".__import__"):
            names.add(name.value.partition(".")[0])
        known = names & self._meanings.known_module_names
        outside = {longer for n in names - known for longer in _names_of_path(n)}
        self._follow(found_place, _Value(frozenset(outside), frozenset(known), True))

    # ---- modules used as values ----

    def _follow_escaped_modules(self) -> None:
        """`tools = lib`, after which `tools.other` may be what `lib` imports as `other`."""
        followed: set[str] = set()
        while True:
            pending = sorted(self._escapes_of_workspace_modules.keys() - followed)
            if not pending:
                return
            for module in pending:
                followed.add(module)
                for name in self._meanings.names_in_module(
                    module, self._attributes_of_unknown_objects
                ):
                    self._follow_member_of_escaped_module(module, name)

    def _follow_member_of_escaped_module(self, module: str, name: str) -> None:
        escapes = self._escapes_of_workspace_modules[module]
        of_module = _Value(frozenset(), frozenset({module}), True)
        member = self._member(escapes[0], of_module, name)
        if not member.leads_outside():
            return
        for place in self._attributes_of_unknown_objects.get(name, []):
            self._follow(place, member)
        if self._is_in_a_string(name):
            for path in member.paths:
                self._places.setdefault(path, {}).update(
                    {id(place.node): place for place in escapes}
                )
                self._escapes.setdefault(path, []).extend(escapes)
            for other in member.modules - {module}:
                self._escapes_of_workspace_modules.setdefault(other, []).extend(escapes)

    def _is_in_a_string(self, name: str) -> bool:
        if self._words_of_strings_if_read is None:
            self._words_of_strings_if_read = self._words_of_strings()
        return name in self._words_of_strings_if_read

    def _words_of_strings(self) -> frozenset[str]:
        """Those of strings that are whole statements, such as docstrings, do not count."""
        texts = [
            node.value
            for file in self._meanings.workspace.files.values()
            for node in ast.walk(file.tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in self._only_looked_at
        ]
        return words_in_text("\n".join(texts))

    def _is_spelled(self, name: str) -> bool:
        return name in self._attributes_of_unknown_objects or self._is_in_a_string(name)

    # ---- answers ----

    def may_be_passed_on(self, module: str) -> bool:
        """Whether the module of the workspace, or a package that holds it, is used as a value."""
        parts = module.split(".")
        return any(
            ".".join(parts[:length]) in self._escapes_of_workspace_modules
            for length in range(1, len(parts) + 1)
        )

    def of(self, suspects: SuspectPaths) -> list[Use]:
        """In the order of the source."""
        found = self._answers.get(suspects)
        if found is None:
            found = [use for path in suspects.paths for use in self._of_path(path)]
            found.sort(key=lambda u: (u.file.path, u.file.start_offset(u.node)))
            self._answers[suspects] = found
        return found

    def _of_path(self, path: str) -> Iterator[Use]:
        if path.startswith(_ANY_OBJECT):
            name = path[len(_ANY_OBJECT) :]
            unknown = (self._attributes_of_unknown_objects, self._unbound_names)
            places = {
                id(place.node): place
                for places_of_name in unknown
                for place in places_of_name.get(name, [])
            }
            for other, found in self._places.items():
                if other.endswith(f".{name}") and not _is_of_python(other):
                    places.update(found)
            for place in places.values():
                yield Use(
                    path, place.file, place.node, self._call_of.get(id(place.node))
                )
            return
        places = self._places.get(path, {})
        for place in places.values():
            yield Use(path, place.file, place.node, self._call_of.get(id(place.node)))
        parts = path.split(".")
        for length in range(1, len(parts)):
            module = ".".join(parts[:length])
            if module in self._escapes and all(map(self._is_spelled, parts[length:])):
                for place in self._escapes[module]:
                    if id(place.node) not in places:
                        yield Use(path, place.file, place.node, None, True)


_NOTHING = _Value(frozenset(), frozenset(), False)
_NOTHING_KNOWN = _Value(frozenset(), frozenset(), True)


def _is_of_python(path: str) -> bool:
    return path.partition(".")[0] in STANDARD_LIBRARY_MODULES


@functools.lru_cache(maxsize=None)
def _names_of_path(path: str) -> frozenset[str]:
    """The path, and that of the module of Python which it is: `dataclasses.inspect` is `inspect`.

    A module in another package that has the name of one of Python, such as `six.moves.builtins`, may be that.
    """
    holder, _, name = path.rpartition(".")
    if not holder:
        return frozenset({path})
    return frozenset(
        name_of_member
        for name_of_holder in _names_of_path(holder)
        for name_of_member in _names_of_member(f"{name_of_holder}.{name}")
    )


def _names_of_member(path: str) -> frozenset[str]:
    holder, _, name = path.rpartition(".")
    if name.lstrip("_") not in STANDARD_LIBRARY_MODULES:
        return frozenset({path})
    if not _is_of_python(path):
        return frozenset({path, name})
    if path.partition(".")[0] in MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED:
        return frozenset({path})
    try:
        found: object = getattr(importlib.import_module(holder), name)
    except (ImportError, AttributeError):
        return frozenset({path})
    return frozenset(
        {path, found.__name__} if isinstance(found, types.ModuleType) else {path}
    )
