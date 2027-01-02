"""An expression such as `item.name` or `self.order.total`, and what visibly gives it another value, for Extract Variable with
`allowAttributeReads`: the user vouches that reading the attributes gives the same each time and does nothing else, and the
tool still refuses where the function itself assigns or deletes one of them.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from typing import Any, Tuple

from riktigrefactor import newer_syntax
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.semantics import ModuleBindings
from riktigrefactor.suspect_calls import (
    is_stored,
    may_call_with_other_arguments,
    stored_suspect_that_it_may_call,
    suspect_given_to,
    uses_at,
)
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.workspace import SourceFile

Path = Tuple[Any, ...]
"""The symbol of a variable, and then the name of each attribute."""

_METHODS_THAT_SET = ("__setattr__", "__delattr__")
_SETTERS = SuspectPaths(
    "builtins.delattr",
    "builtins.setattr",
    "*.delattr",
    "*.setattr",
    *(f"builtins.object.{name}" for name in _METHODS_THAT_SET),
    *(f"*.{name}" for name in _METHODS_THAT_SET),
)
_VARS = SuspectPaths("builtins.vars", "*.vars")
_ATTRIBUTES_THAT_HOLD_OTHERS = ("__dict__", "__class__")
_DICTIONARY = "__dict__"


def variable_of_attribute_reads(expression: ast.expr) -> ast.Name | None:
    """`item` of `item.name`; None for an expression that is not made only of attribute reads of a variable."""
    if not isinstance(expression, ast.Attribute):
        return None
    node: ast.expr = expression
    while isinstance(node, ast.Attribute):
        node = node.value
    return node if isinstance(node, ast.Name) else None


def visible_changes_of_attributes(
    context: AnalyzedWorkspace,
    module: ModuleBindings,
    function: ast.AST,
    expression: ast.Attribute,
) -> Iterator[ast.AST]:
    """What in the function assigns or deletes one of the attributes that the expression reads, of the same object: by the same
    name, or by one that a plain assignment anywhere in the file gives it, such as `same = item`.
    """
    places = _Places(module)
    read = _objects_and_attributes_read(places, expression)

    def is_changed(base: ast.AST, attribute: str | None) -> bool:
        """`attribute` is None when it is not known."""
        path = places.path(base)
        return any(
            attribute in (None, name) and places.are_the_same(path, read_from)
            for read_from, name in read
        )

    for node in ast.walk(function):
        if isinstance(node, ast.Attribute):
            if node.attr in _ATTRIBUTES_THAT_HOLD_OTHERS:
                is_a_change = is_changed(node.value, None) and (
                    node.attr == "__dict__" or not isinstance(node.ctx, ast.Load)
                )
            else:
                is_a_change = not isinstance(node.ctx, ast.Load) and is_changed(
                    node.value, node.attr
                )
        elif isinstance(node, ast.Call):
            is_a_change = (
                _may_set_attributes_of_any_object(context, module.file, node)
                or _sets_through_the_result_of_a_call(node, {name for _, name in read})
            ) or any(
                is_changed(base, attribute)
                for base, attribute in _objects_whose_attributes_it_sets(
                    context, module.file, node
                )
            )
        else:
            is_a_change = False
        if is_a_change:
            yield node


def _objects_and_attributes_read(
    places: _Places, expression: ast.expr
) -> list[tuple[Path, str]]:
    read = []
    while isinstance(expression, ast.Attribute):
        path = places.path(expression.value)
        if path is not None:
            read.append((path, expression.attr))
        expression = expression.value
    return read


def dictionary_that_is_kept(
    context: AnalyzedWorkspace, module: ModuleBindings, expression: ast.Attribute
) -> ast.AST | None:
    """Where the file gets the `__dict__` of an object that the expression reads from, and does not use it on the spot:
    `d = vars(item)`, `keep(item.__dict__)`. A write through it can be anywhere, and looks like one to any dictionary.
    """
    places = _Places(module)
    objects = [path for path, _ in _objects_and_attributes_read(places, expression)]

    def is_read_from(node: ast.AST) -> bool:
        path = places.path(node)
        return any(places.are_the_same(path, one) for one in objects)

    parents = {
        id(child): parent
        for parent in ast.walk(module.file.tree)
        for child in ast.iter_child_nodes(parent)
    }
    for node in ast.walk(module.file.tree):
        if isinstance(node, ast.Attribute) and node.attr == _DICTIONARY:
            is_kept = is_read_from(node.value) and not _is_used_on_the_spot(
                node, parents
            )
        elif isinstance(node, ast.Call):
            names_it = _may_call(context, module.file, node, _VARS) or any(
                isinstance(argument, ast.Constant) and argument.value == _DICTIONARY
                for argument in node.args
            )
            given = list(node.args)
            if isinstance(node.func, ast.Attribute):
                given.append(node.func.value)
            is_kept = (
                names_it
                and any(map(is_read_from, given))
                and not _is_used_on_the_spot(node, parents)
            )
        elif isinstance(node, newer_syntax.MatchClass):
            is_kept = _DICTIONARY in node.kwd_attrs
        elif isinstance(node, ast.Constant) and node.value == _DICTIONARY:
            parent = parents[id(node)]  # `attrgetter("__dict__")`; getattr is above
            is_kept = not (
                isinstance(parent, ast.Call)
                and getattr(parent.func, "id", None) in ("getattr", "hasattr")
            )
        else:
            is_kept = False
        if is_kept or _stores_vars(context, node):
            return node
    return None


def _stores_vars(context: AnalyzedWorkspace, node: ast.AST) -> bool:
    """`get = vars`, and then `get(item)`."""
    return any(
        is_stored(use) and not use.is_of_its_module
        for use in uses_at(context, node, _VARS)
    )


def _may_call(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call, suspects: SuspectPaths
) -> bool:
    return (
        bool(uses_at(context, call.func, suspects))
        or stored_suspect_that_it_may_call(context, file, call, suspects) is not None
    )


def _is_used_on_the_spot(node: ast.AST, parents: dict[int, ast.AST]) -> bool:
    """`vars(item)["name"]`, `vars(item).get("name")`, and `"name" in vars(item)`: nothing keeps the dictionary."""
    parent = parents[id(node)]
    if isinstance(parent, ast.Attribute):
        around = parents[id(parent)]
        return (
            isinstance(around, ast.Call)
            and around.func is parent
            and not parent.attr.startswith("_")
        )
    return (isinstance(parent, ast.Subscript) and parent.value is node) or isinstance(
        parent, (ast.Compare, ast.Expr)
    )


def _sets_through_the_result_of_a_call(call: ast.Call, attributes: set[str]) -> bool:
    """`super().__setattr__("name", value)`, which sets it of `self`."""
    function = call.func
    return (
        isinstance(function, ast.Attribute)
        and function.attr in _METHODS_THAT_SET
        and isinstance(function.value, ast.Call)
        and _literal_name(call.args[:1]) in {None, *attributes}
    )


def _may_set_attributes_of_any_object(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call
) -> bool:
    """`map(setattr, items, names, values)`, or `put("name", 1)` after `put = partial(setattr, item)`."""
    return any(
        suspect_given_to(context, file, call, suspects) is not None
        or may_call_with_other_arguments(context, file, call, suspects)
        for suspects in (_SETTERS, _VARS)
    )


def _objects_whose_attributes_it_sets(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call
) -> Iterator[tuple[ast.AST, str | None]]:
    """`setattr(item, "name", value)`, `item.__setattr__("name", value)`, `object.__setattr__(item, "name", value)`, and
    `vars(item)`, each with the name of the attribute, or None when it is computed.
    """
    function = call.func
    if _may_call(context, file, call, _VARS) and call.args:
        yield call.args[0], None
    is_a_method_that_sets = getattr(function, "attr", None) in _METHODS_THAT_SET
    if not is_a_method_that_sets and not _may_call(context, file, call, _SETTERS):
        return
    given = list(call.args)
    if isinstance(function, ast.Attribute):
        yield function.value, _literal_name(given[:1])
    if given:
        yield given[0], _literal_name(given[1:2])


def _literal_name(arguments: list[ast.expr]) -> str | None:
    if arguments and isinstance(arguments[0], ast.Constant):
        value = arguments[0].value
        return value if isinstance(value, str) else None
    return None


class _Places:
    """The variables and attributes that hold the same object, as far as plain assignments of the file tell.

    When `a` and `b` do, so do `a.next` and `b.next`. The classes are closed under that rule over every path that is asked
    for (a congruence closure), so a path of any length is found, also where `node = node.next` makes paths without end.
    """

    def __init__(self, module: ModuleBindings) -> None:
        self.module = module
        self._parent: dict[Path, Path] = {}
        self._is_closed = True
        for node in ast.walk(module.file.tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    self._note(target, node.value)
            elif isinstance(node, ast.AnnAssign) or type(node).__name__ == "NamedExpr":
                self._note(node.target, node.value)  # type: ignore[attr-defined]

    def _note(self, target: ast.AST, value: ast.AST | None) -> None:
        if isinstance(value, ast.IfExp):
            self._note(target, value.body)
            self._note(target, value.orelse)
        elif isinstance(value, ast.BoolOp):
            for operand in value.values:
                self._note(target, operand)
        elif type(value).__name__ == "NamedExpr":
            self._note(target, value.target)
            self._note(target, value.value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            if isinstance(value, (ast.Tuple, ast.List)):
                for one_target, one_value in _paired(target.elts, value.elts):
                    self._note(one_target, one_value)
        else:
            left, right = self.path(target), self.path(value)
            if left is not None and right is not None:
                self._join(left, right)

    def path(self, node: ast.AST | None) -> Path | None:
        steps: list[str] = []
        while isinstance(node, ast.Attribute):
            steps.append(node.attr)
            node = node.value
        if type(node).__name__ == "NamedExpr":
            node = node.target
        if not isinstance(node, ast.Name):
            return None
        occurrences = self.module.occurrences_of_node(node)
        return (occurrences[0].symbol, *reversed(steps)) if occurrences else None

    def are_the_same(self, first: Path | None, second: Path) -> bool:
        if first is None:
            return False
        self._add(first)
        self._add(second)
        self._close()
        return self._find(first) == self._find(second)

    def _add(self, path: Path) -> None:
        for length in range(1, len(path) + 1):
            if path[:length] not in self._parent:
                self._parent[path[:length]] = path[:length]
                self._is_closed = False

    def _find(self, path: Path) -> Path:
        while self._parent[path] != path:
            path = self._parent[path]
        return path

    def _join(self, first: Path, second: Path) -> None:
        self._add(first)
        self._add(second)
        self._parent[self._find(first)] = self._find(second)
        self._is_closed = False

    def _close(self) -> None:
        while not self._is_closed:
            self._is_closed = True
            holders: dict[tuple[Path, str], Path] = {}
            for path in list(self._parent):
                if len(path) == 1:
                    continue
                other = holders.setdefault((self._find(path[:-1]), path[-1]), path)
                if self._find(other) != self._find(path):
                    self._join(other, path)


def _paired(
    targets: list[ast.expr], values: list[ast.expr]
) -> Iterator[tuple[ast.expr, ast.expr]]:
    """Each target with the value that it gets, or with each that it may get where a starred value has an unknown length."""
    targets, values = list(targets), list(values)
    for index in (0, -1):
        while (
            targets
            and values
            and not isinstance(targets[index], ast.Starred)
            and not isinstance(values[index], ast.Starred)
        ):
            yield targets.pop(index), values.pop(index)
    if any(isinstance(value, ast.Starred) for value in values):
        for target in targets:
            for value in values:
                if not isinstance(target, ast.Starred) and not isinstance(
                    value, ast.Starred
                ):
                    yield target, value
