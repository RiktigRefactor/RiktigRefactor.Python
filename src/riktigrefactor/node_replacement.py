"""Replaces nodes in a syntax tree, to build the tree that an edit is expected to give."""

from __future__ import annotations

import ast


def replace_nodes(tree: ast.AST, replacements: dict[int, ast.AST]) -> None:
    """Puts each replacement where the node with that `id` is."""

    class Replacer(ast.NodeTransformer):
        def visit(self, node: ast.AST) -> ast.AST:
            return self.generic_visit(replacements.get(id(node), node))

    Replacer().visit(tree)
