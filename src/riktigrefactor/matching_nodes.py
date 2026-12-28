"""Finds the node at the same place in another syntax tree of the same shape, such as a copy."""

from __future__ import annotations

import ast
import copy
from typing import TypeVar

from riktigrefactor.strict_zip import zip_strict

_Node = TypeVar("_Node", bound=ast.AST)


class MatchingNodes:
    """The nodes that match those of the trees that were added, also when either tree changes afterwards."""

    def __init__(self) -> None:
        self._node_and_match: dict[int, tuple[ast.AST, ast.AST]] = {}
        """By the `id` of the node, which stays its own as long as the node is here."""

    def add(self, tree: ast.AST, matching_tree: ast.AST) -> None:
        for node, match in zip_strict(ast.walk(tree), ast.walk(matching_tree)):
            self._node_and_match[id(node)] = (node, match)

    def add_copy_of(self, tree: _Node) -> _Node:
        """Returns the copy, whose nodes match those of the tree."""
        copied = copy.deepcopy(tree)
        self.add(tree, copied)
        return copied

    def of(self, node: _Node) -> _Node:
        _, match = self._node_and_match[id(node)]
        assert isinstance(match, type(node))
        return match
