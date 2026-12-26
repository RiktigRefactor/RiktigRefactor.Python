"""An expression such as `item.name` or `self.order.total`, and what visibly gives it another value, for Extract Variable with
`allowAttributeReads`: the user vouches that reading the attributes gives the same each time and does nothing else, and the
tool still refuses where the function itself assigns or deletes one of them.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from typing import Any, Tuple

from riktigrefactor.semantics import ModuleBindings

Path = Tuple[Any, ...]
"""The symbol of a variable, and then the name of each attribute."""

_MOST_STEPS = 8
_MOST_PATHS = 200
_SETTERS = ("setattr", "delattr", "__setattr__", "__delattr__")
_ATTRIBUTES_THAT_HOLD_OTHERS = ("__dict__", "__class__")


def variable_of_attribute_reads(expression: ast.expr) -> ast.Name | None:
    """`item` of `item.name`; None for an expression that is not made only of attribute reads of a variable."""
    if not isinstance(expression, ast.Attribute):
        return None
    node: ast.expr = expression
    while isinstance(node, ast.Attribute):
        node = node.value
    return node if isinstance(node, ast.Name) else None


def visible_changes_of_attributes(
    module: ModuleBindings, function: ast.AST, expression: ast.Attribute
) -> Iterator[ast.AST]:
    """What in the function assigns or deletes one of the attributes that the expression reads, of the same object: by the same
    name, or by one that a plain assignment anywhere in the function gives it, such as `same = item`.
    """
    nodes = list(ast.walk(function))
    places = _Places(module, nodes)
    read: list[tuple[set[Path], str]] = []
    step: ast.expr = expression
    while isinstance(step, ast.Attribute):
        path = places.path(step.value)
        if path is not None:
            read.append((places.of_the_same_object(path), step.attr))
        step = step.value

    def is_changed(base: ast.AST, attribute: str | None) -> bool:
        """`attribute` is None when it is not known."""
        path = places.path(base)
        return any(
            path in objects and attribute in (None, name) for objects, name in read
        )

    for node in nodes:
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
            is_a_change = any(
                is_changed(base, attribute)
                for base, attribute in _objects_whose_attributes_it_sets(node)
            )
        else:
            is_a_change = False
        if is_a_change:
            yield node


def _objects_whose_attributes_it_sets(
    call: ast.Call,
) -> Iterator[tuple[ast.AST, str | None]]:
    """`setattr(item, "name", value)`, `item.__setattr__("name", value)`, `object.__setattr__(item, "name", value)`, and
    `vars(item)`, each with the name of the attribute, or None when it is computed.
    """
    function = call.func
    name = getattr(function, "attr", getattr(function, "id", None))
    if name == "vars" and call.args:
        yield call.args[0], None
    if name not in _SETTERS:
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
    """The variables and attributes that hold the same object, as far as plain assignments of the function tell."""

    def __init__(self, module: ModuleBindings, nodes: list[ast.AST]) -> None:
        self.module = module
        self.same: list[tuple[Path, Path]] = []
        for node in nodes:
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
            self._note(target, value.target)  # type: ignore[union-attr]
        elif isinstance(target, (ast.Tuple, ast.List)):
            if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(
                target.elts
            ):
                for one_target, one_value in zip(target.elts, value.elts):
                    self._note(one_target, one_value)
        else:
            left, right = self.path(target), self.path(value)
            if left is not None and right is not None:
                self.same.append((left, right))

    def path(self, node: ast.AST | None) -> Path | None:
        steps: list[str] = []
        while isinstance(node, ast.Attribute):
            steps.append(node.attr)
            node = node.value
        if type(node).__name__ == "NamedExpr":
            node = node.target  # type: ignore[union-attr]
        if not isinstance(node, ast.Name):
            return None
        occurrences = self.module.occurrences_of_node(node)
        return (occurrences[0].symbol, *reversed(steps)) if occurrences else None

    def of_the_same_object(self, path: Path) -> set[Path]:
        found = {path}
        to_follow = [path]
        while to_follow and len(found) < _MOST_PATHS:
            current = to_follow.pop()
            for pair in self.same:
                for one, other in (pair, pair[::-1]):
                    if current[: len(one)] != one:
                        continue
                    new = other + current[len(one) :]
                    if new not in found and len(new) <= _MOST_STEPS:
                        found.add(new)
                        to_follow.append(new)
        return found
