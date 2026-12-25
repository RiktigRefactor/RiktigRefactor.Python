"""Finds the code of a function that visibly changes an object that an expression reads: `prices[0] = 0`, `del order.total`,
`prices += more`, or `prices.append(1)` for `sum(prices)`, also through a likely alias, as after `best = prices`.

It is for refusing, and so counts what may well be a change. It is no proof that nothing changes the object: a function
that gets it can change it out of sight.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from typing import Any, Tuple

from riktigrefactor.semantics import (
    BINDING_ROLES,
    ModuleBindings,
    OccurrenceRole,
    SymbolKind,
)

Path = Tuple[Any, ...]
"""Where an object is: the symbol of a variable, or the `id` of an expression that makes the object, and then a step for
each attribute (`.total`) or element (`[]`, whichever it is)."""

_ELEMENT = "[]"
_MOST_STEPS = 8
_MOST_PATHS = 500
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
} | {"copy", "get", "items", "keys", "values"}
_CALLS_THAT_GIVE_AN_ELEMENT = {"get", "setdefault"}


class VisibleChanges:
    def __init__(self, module: ModuleBindings, function: ast.AST) -> None:
        self.module = module
        self.nodes = list(ast.walk(function))
        self._bindings_by_symbol: dict | None = None
        self._modules: set[int] = set()
        """The `id` of the name in each `import name` of the file."""
        self.aliases: dict[Path, set[Path]] = {}
        for node in self.nodes:
            self._note_aliases(node)

    def of_objects_read_by(
        self, expression: ast.expr, occurrences: Sequence[ast.expr]
    ) -> Iterator[ast.AST]:
        """The nodes that change one. A call in an occurrence counts only when its method is known to change the object."""
        in_occurrences = {
            id(node) for occurrence in occurrences for node in ast.walk(occurrence)
        }
        read = [
            (other, is_whole)
            for path, is_whole in self._reads(expression, is_result=True)
            for other in self._with_aliases(path)
        ]
        for node, path, assigned in self._changes():
            is_known_to_change = (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _CHANGING_METHODS
            )
            if id(node) in in_occurrences and not is_known_to_change:
                continue
            changed = {(*other, *assigned) for other in self._with_aliases(path)}
            if any(
                _is_changed(read_path, is_whole, changed_path, not assigned)
                for read_path, is_whole in read
                for changed_path in changed
            ):
                yield node

    def _path(self, node: ast.AST) -> Path | None:
        steps = []
        while True:
            if isinstance(node, ast.Attribute):
                steps.append(f".{node.attr}")
            elif isinstance(node, ast.Subscript) and not isinstance(
                node.slice, ast.Slice
            ):
                steps.append(_ELEMENT)
            else:
                break
            node = node.value
        if not isinstance(node, ast.Name):
            return None
        occurrences = self.module.occurrences_of_node(node)
        if not occurrences:
            return None
        return (occurrences[0].symbol, *reversed(steps))

    # ---- what the expression reads ----

    def _reads(
        self, node: ast.AST, *, is_result: bool = False
    ) -> Iterator[tuple[Path, bool]]:
        """Each place, and whether what is in the object there matters too, which it does not for the result itself."""
        path = self._path(node)
        if path is not None:
            yield path, not is_result
            while isinstance(node, (ast.Attribute, ast.Subscript)):
                if isinstance(node, ast.Subscript):
                    yield from self._reads(node.slice)
                node = node.value
            return
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            yield from self._reads(node.func.value)
        for child in ast.iter_child_nodes(node):
            yield from self._reads(child)

    # ---- what the function changes ----

    def _changes(self) -> Iterator[tuple[ast.AST, Path, Path]]:
        """Each node, the object, and the step to what is assigned or deleted in it; no step when a call or `+=` changes it."""
        for node in self.nodes:
            changed: ast.AST | None = None
            if isinstance(node, (ast.Attribute, ast.Subscript)):
                if not isinstance(node.ctx, ast.Load):
                    base = self._path(node.value)
                    if base is not None:
                        is_attribute = isinstance(node, ast.Attribute)
                        step = f".{node.attr}" if is_attribute else _ELEMENT
                        yield node, base, (step,)
            elif isinstance(node, ast.AugAssign):
                changed = node.target
            elif isinstance(node, ast.Call):
                changed = self._object_that_a_call_may_change(node)
            path = self._path(changed) if changed is not None else None
            if path is not None:
                yield node, path, ()

    def _object_that_a_call_may_change(self, call: ast.Call) -> ast.AST | None:
        function = call.func
        if isinstance(function, ast.Name):
            sets_an_attribute = function.id in ("setattr", "delattr") and call.args
            return call.args[0] if sets_an_attribute else None
        if not isinstance(function, ast.Attribute) or function.attr in _READING_METHODS:
            return None
        return None if self._is_a_module(function.value) else function.value

    def _is_a_module(self, node: ast.AST) -> bool:
        """`math` after `import math`, or `os.path`; and a builtin, such as `str` in `str.join(...)`."""
        path = self._path(node)
        if path is None:
            return False
        roles_and_nodes = self._bindings().get(path[0], [])
        if not roles_and_nodes:
            return path[0].kind in (SymbolKind.BUILTIN, SymbolKind.MODULE)
        return all(
            role is OccurrenceRole.IMPORT_BINDING and id(bound) in self._modules
            for role, bound in roles_and_nodes
        )

    def _bindings(self) -> dict[Any, list[tuple[OccurrenceRole, ast.AST]]]:
        if self._bindings_by_symbol is None:
            self._bindings_by_symbol = {}
            for occurrence in self.module.occurrences:
                if occurrence.role in BINDING_ROLES:
                    self._bindings_by_symbol.setdefault(occurrence.symbol, []).append(
                        (occurrence.role, occurrence.node)
                    )
            self._modules = {
                id(alias)
                for node in ast.walk(self.module.file.tree)
                if isinstance(node, ast.Import)
                for alias in node.names
            }
        return self._bindings_by_symbol

    # ---- aliases ----

    def _with_aliases(self, path: Path) -> set[Path]:
        """Every place that the object may be at, as far as plain assignments anywhere in the function tell."""
        found = {path}
        to_follow = [path]
        while to_follow and len(found) < _MOST_PATHS:
            current = to_follow.pop()
            for length in range(1, len(current) + 1):
                for source in self.aliases.get(current[:length], ()):
                    other = source + current[length:]
                    if other not in found and len(other) <= _MOST_STEPS:
                        found.add(other)
                        to_follow.append(other)
        return found

    def _note_aliases(self, node: ast.AST) -> None:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                self._note_alias(target, node.value)
        elif (isinstance(node, ast.AnnAssign) and node.value is not None) or type(
            node
        ).__name__ == "NamedExpr":
            self._note_alias(node.target, node.value)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            for source in self._containers_iterated(node.iter):
                self._note_elements(node.target, (*source, _ELEMENT))
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            self._note_alias(node.optional_vars, node.context_expr)

    def _note_alias(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, (ast.Tuple, ast.List)):
            if (
                isinstance(value, (ast.Tuple, ast.List))
                and len(value.elts) == len(target.elts)
                and not any(
                    isinstance(item, ast.Starred)
                    for item in (*value.elts, *target.elts)
                )
            ):
                for one_target, one_value in zip(target.elts, value.elts):
                    self._note_alias(one_target, one_value)
            else:
                for source in self._sources(value):
                    self._note_elements(target, (*source, _ELEMENT))
            return
        place = self._path(target)
        if place is not None:
            self.aliases.setdefault(place, set()).update(self._sources(value))

    def _note_elements(self, target: ast.expr, source: Path) -> None:
        if isinstance(target, (ast.Tuple, ast.List)):
            for item in target.elts:
                self._note_elements(item, source)
                self._note_elements(item, (*source, _ELEMENT))
            return
        place = self._path(target)
        if place is not None:
            self.aliases.setdefault(place, set()).add(source)

    def _sources(self, value: ast.expr) -> list[Path]:
        if isinstance(value, ast.BoolOp):
            return [path for item in value.values for path in self._sources(item)]
        if isinstance(value, ast.IfExp):
            return [*self._sources(value.body), *self._sources(value.orelse)]
        if type(value).__name__ == "NamedExpr":
            return self._sources(value.value)
        if (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Attribute)
            and value.func.attr in _CALLS_THAT_GIVE_AN_ELEMENT
        ):
            container = self._path(value.func.value)
            if container is not None:
                return [(*container, _ELEMENT)]
        path = self._path(value)
        return [path or self._path_of_new_object(value)]

    def _path_of_new_object(self, value: ast.expr) -> Path:
        """Notes what is in it, when it is written there, as in `(first, second)`."""
        items: list[ast.expr] = []
        if isinstance(value, (ast.Tuple, ast.List, ast.Set)):
            items = value.elts
        elif isinstance(value, ast.Dict):
            items = value.values
        for item in items:
            for source in self._sources(item):
                self.aliases.setdefault((id(value), _ELEMENT), set()).add(source)
        return (id(value),)

    def _containers_iterated(self, iterable: ast.expr) -> list[Path]:
        """`orders` in `for order in orders`, and in `enumerate(orders)`, `zip(orders, names)`, or `orders.values()`."""
        if isinstance(iterable, ast.Call):
            around = list(iterable.args)
            if isinstance(iterable.func, ast.Attribute):
                around.append(iterable.func.value)
            return [path for item in around for path in self._containers_iterated(item)]
        if isinstance(iterable, ast.Subscript) and isinstance(
            iterable.slice, ast.Slice
        ):
            return self._containers_iterated(iterable.value)
        return [self._path(iterable) or self._path_of_new_object(iterable)]


def _is_changed(read: Path, is_whole: bool, changed: Path, is_inside: bool) -> bool:
    """Whether the change at the one place can be seen in what is read at the other."""
    if read[: len(changed)] == changed:
        return not is_inside or len(read) > len(changed) or is_whole
    return is_whole and changed[: len(read)] == read
