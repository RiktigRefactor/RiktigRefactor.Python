"""The positions that the tool finds itself, where older versions of `ast` give none or wrong ones."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

from riktigrefactor import syntax_trees
from riktigrefactor.f_string_positions import correct_positions
from riktigrefactor.import_positions import add_positions_of_imported_names
from riktigrefactor.protocol import RefusalError
from riktigrefactor.syntax_trees_before_python_3_8 import (
    IS_BEFORE_PYTHON_3_8,
    as_in_python_3_8,
)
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
c = f"{'é}'}{one}{(two)}{ (three) }\\N{DIGIT ONE}{four}{five != six}{seven}"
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


BRACKETS = """\
(one)[ 1:two , (three), ::"]" ,]; one[(two) : (three)]; one[two, three]; é[:][
    "é]":  # ]
    f(three)
]
f(*(one or two), four = (three), ** (five), é=[six[1:2], 3], seven=lambda *, a=1: a)
class A(B, metaclass=(C), **{"a": 1}): pass
def g(a: (int), *b: str, c, d: ( ( int ) ) = 1, e: "x" = (2), **h: int) -> A[1:2]: pass
one[lambda x=lambda: 1, *y: {x: y}, 5:6]
"""


PROGRAM = '''\
@one.two(three)
@four
async def five(six, seven: int = 8, *nine, ten=(11), **twelve) -> "thirteen":
    async with (one) as two, three: await four(x for x in (one))
    async for one, in two: yield
    return (yield from (one)), [*two, 3]

class Six((Seven), metaclass=Eight): nine = 10; eleven = (12, 13);

if (one).two[3](4)(five=6): pass
elif not (one or two) and three: del (one, two), three
else:
    raise (One) from two
try:
    assert (one), "two" \\
        'three'
except (One, Two) as three: one += - (2) ** 3 * four - 5
except Six: pass
finally: print("""one
é two"""); é = b"1" if (one) else ...
while one < (two) <= three: one: int = (two)
else: global five; break
lambda: (one, *two), lambda three, *four, five=6, **seven: {8, 9}
{(one): two for one, two in three if four if five for six in (seven)}, {one: (two), **three}
[(one) for one in two], {one for one in two}, (one for one in two), (), [], {}, ((one)), one[:, ::two], one[::]
'''


def parse(text: str) -> ast.AST:
    """As Python gives it, except what Python 3.8 has and 3.7 has not."""
    tree = ast.parse(text)
    return as_in_python_3_8(tree, text, "exec") if IS_BEFORE_PYTHON_3_8 else tree


def text_of(node: ast.AST, source: TextPositions) -> str:
    start = source.offset_of(node.lineno, node.col_offset)
    return source.text[start : source.offset_of(node.end_lineno, node.end_col_offset)]


@pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")
def test_names_in_f_strings_are_found():
    tree = parse(F_STRINGS)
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
    tree = parse(IMPORTS)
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


@pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")
def test_what_older_versions_leave_out_of_brackets_in_an_f_string_is_found():
    text = 'f"{f(one=two[3:4])}"'
    tree = syntax_trees.parse(text)
    source = TextPositions(text)
    found = {
        type(node).__name__: text_of(node, source)
        for node in ast.walk(tree)
        if isinstance(node, (ast.keyword, ast.Slice))
    }
    assert found == {"keyword": "one=two[3:4]", "Slice": "3:4"}


def test_what_older_versions_leave_out_of_brackets_is_found():
    tree = syntax_trees.parse(BRACKETS)
    source = TextPositions(BRACKETS)

    def texts(kind: type[ast.AST]) -> list[str]:
        nodes = [node for node in ast.walk(tree) if isinstance(node, kind)]
        nodes.sort(key=lambda node: (node.lineno, node.col_offset))
        return [" ".join(text_of(node, source).split()) for node in nodes]

    assert texts(ast.Slice) == [
        "1:two",
        '::"]"',
        "(two) : (three)",
        ":",
        '"é]": # ] f(three)',
        "1:2",
        "1:2",
        "5:6",
    ]
    assert texts(ast.Tuple) == [
        '1:two , (three), ::"]" ,',
        "two, three",
        "lambda x=lambda: 1, *y: {x: y}, 5:6",
    ]
    assert texts(ast.keyword) == [
        "four = (three)",
        "** (five)",
        "é=[six[1:2], 3]",
        "seven=lambda *, a=1: a",
        "metaclass=(C)",
        '**{"a": 1}',
    ]
    assert texts(ast.Starred) == ["*(one or two)"]
    assert texts(ast.arg) == [
        "a",
        "a: (int)",
        "b: str",
        "c",
        "d: ( ( int ) )",
        'e: "x"',
        "h: int",
        "x",
        "y",
    ]


@pytest.mark.skipif(sys.version_info < (3, 8), reason="new in Python 3.8")
def test_a_name_in_a_field_that_prints_its_expression_is_found():
    text = 'f"{one}\\n{two = !r:>{three}}"'
    source = TextPositions(text)

    names = [n for n in ast.walk(syntax_trees.parse(text)) if isinstance(n, ast.Name)]

    assert sorted(text_of(name, source) for name in names) == ["one", "three", "two"]


@pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")
def test_every_part_of_a_program_is_found():
    source = TextPositions(PROGRAM)
    texts = [
        f"{type(node).__name__}: {' '.join(text_of(node, source).split())}"
        for node in ast.walk(syntax_trees.parse(PROGRAM))
        if hasattr(node, "lineno") and not isinstance(node, ast.alias)
    ]
    approved = Path(__file__).with_name("every_part_of_a_program.txt")
    assert texts == approved.read_text(encoding="utf-8").splitlines()


def test_a_semicolon_at_the_end_of_a_block_belongs_to_the_block():
    text = "def f():\n    if x: a \\\n ;\nfor x in y: a\ntry: a\nfinally: b ; # ;\n"
    source = TextPositions(text)

    texts = [text_of(node, source) for node in syntax_trees.parse(text).body]

    assert texts == [
        "def f():\n    if x: a \\\n ;",
        "for x in y: a",
        "try: a\nfinally: b ;",
    ]


def test_a_changed_syntax_tree_compiles():
    tree = syntax_trees.parse("found = [1, 2, 3][1:][0], {(4, 5): 6}[4, 5]")
    names: dict[str, object] = {}

    exec(compile(syntax_trees.compilable(tree), "main.py", "exec"), names)

    assert names["found"] == (2, 6)


def test_a_text_that_does_not_fit_the_syntax_tree_is_an_error():
    if sys.version_info >= (3, 6):
        with pytest.raises(ValueError, match="Python 3.10.6 and later"):
            correct_positions(parse('f"{one}"'), 'f"{two}"')
    with pytest.raises(ValueError, match="Python 3.10 and later"):
        add_positions_of_imported_names(parse("import one"), "import two")


def test_a_file_whose_positions_cannot_be_established_is_refused(monkeypatch):
    def fail(tree: ast.AST, text: str) -> None:
        raise ValueError("cannot be established")

    monkeypatch.setattr("riktigrefactor.syntax_trees.POSITIONS_MAY_BE_WRONG", True)
    monkeypatch.setattr("riktigrefactor.syntax_trees.correct_positions", fail)
    with pytest.raises(RefusalError, match="cannot be established"):
        SourceFile("main.py", "one")
