"""`ast.unparse`, which is new in Python 3.9, and `ast.get_source_segment`, which is new in Python 3.8."""

from __future__ import annotations

import ast
import sys

from riktigrefactor.text_positions import TextPositions

if sys.version_info >= (3, 9):
    from ast import unparse
else:
    from astunparse import unparse

__all__ = ["source_segment", "unparse"]


def source_segment(text: str, node: ast.AST) -> str:
    source = TextPositions(text)
    start = source.offset_of(node.lineno, node.col_offset)
    return text[start : source.offset_of(node.end_lineno, node.end_col_offset)]
