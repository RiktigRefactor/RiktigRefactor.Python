"""The positions that the tool finds itself, where older versions of `ast` give none or wrong ones."""

import ast

import pytest

from riktigrefactor.f_string_positions import correct_positions
from riktigrefactor.import_positions import add_positions_of_imported_names
from riktigrefactor.protocol import RefusalError
from riktigrefactor.text_positions import TextPositions
from riktigrefactor.workspace import SourceFile

F_STRINGS = '''\
a = f"""
{one} {two
 + three} {
 four} é {five:>{six}} {
seven}"""
b = ("plain" f"{one}"
     f"é{two} {three!r}" '{no}' rf"\\d{four}" f"{{{five}}}{{no}}")
c = f"{'é}'}{one}{(two)}{ (three) }\\N{DIGIT ONE}{four}{five != six}{seven=}"
d = f"{f'{one}{two}'} {[three for three in (four, five)]} {six:{seven}.{eight}}"
if one:
	e = f"	{two}	{ {one: two}[three] }"
f = f"\\
{one} {two}"
'''

IMPORTS = """\
import one, two.three as four; import five . six
from seven import (  # one, two
    eight as nine,
    ten,
)
from .eleven import twelve \\
    as thirteen, é
from . import fourteen
if one: from fifteen import *
"""


def text_of(node: ast.AST, source: TextPositions) -> str:
    start = source.offset_of(node.lineno, node.col_offset)
    return source.text[start : source.offset_of(node.end_lineno, node.end_col_offset)]


def test_names_in_f_strings_are_found():
    tree = ast.parse(F_STRINGS)
    names = [node for node in ast.walk(tree) if isinstance(node, ast.Name)]
    inside = {
        id(name)
        for string in ast.walk(tree)
        if isinstance(string, ast.JoinedStr)
        for name in ast.walk(string)
    }
    for name in names:
        if id(name) in inside:
            name.lineno = name.end_lineno = 1
            name.col_offset = name.end_col_offset = 0

    correct_positions(tree, F_STRINGS)

    source = TextPositions(F_STRINGS)
    assert [text_of(name, source) for name in names] == [name.id for name in names]
    positions = [(n.lineno, n.col_offset) for n in names if id(n) in inside]
    assert len(set(positions)) == len(positions) == 34


def test_imported_names_are_found():
    tree = ast.parse(IMPORTS)
    aliases = [node for node in ast.walk(tree) if isinstance(node, ast.alias)]

    add_positions_of_imported_names(tree, IMPORTS)

    source = TextPositions(IMPORTS)
    assert sorted(" ".join(text_of(a, source).split()) for a in aliases) == [
        "*",
        "eight as nine",
        "five . six",
        "fourteen",
        "one",
        "ten",
        "twelve \\ as thirteen",
        "two.three as four",
        "é",
    ]


def test_a_text_that_does_not_fit_the_syntax_tree_is_an_error():
    with pytest.raises(ValueError, match="Python 3.10.6 and later"):
        correct_positions(ast.parse('f"{one}"'), 'f"{two}"')
    with pytest.raises(ValueError, match="Python 3.10 and later"):
        add_positions_of_imported_names(ast.parse("import one"), "import two")


def test_a_file_whose_positions_cannot_be_established_is_refused(monkeypatch):
    def fail(tree: ast.AST, text: str) -> None:
        raise ValueError("cannot be established")

    monkeypatch.setattr("riktigrefactor.workspace.POSITIONS_MAY_BE_WRONG", True)
    monkeypatch.setattr("riktigrefactor.workspace.correct_positions", fail)
    with pytest.raises(RefusalError, match="cannot be established"):
        SourceFile("main.py", 'f"{one}"')
