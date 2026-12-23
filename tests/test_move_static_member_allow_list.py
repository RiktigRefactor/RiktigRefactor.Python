"""Move Static Member accepts only members and classes that its allow-list has a reason for, and checks its own result."""

import ast
import re
import sys

import pytest
from inline_approval import verify_inline
from syntax_tree_classes import (
    MATCH_NODES,
    NODES_NEW_IN_PYTHON_3_6,
    NODES_NEW_IN_PYTHON_3_8,
    concrete_node_classes,
    names_of_concrete_node_classes,
)

from riktigrefactor import move_static_member as module
from riktigrefactor import syntax_trees
from riktigrefactor.markers import strip_markers
from riktigrefactor.move_static_member import move_static_member
from riktigrefactor.move_static_member_allow_list import (
    ATTRIBUTE_VALUE_NODES,
    CLASS_BODY_STATEMENTS,
    STATIC_METHOD_NODES,
    unsupported_class_body_statement,
    unsupported_syntax_in_method,
    unsupported_value,
)
from riktigrefactor.protocol import MoveStaticMemberRequest, Success
from riktigrefactor.workspace import Workspace

OF_LATER_VERSIONS = {"TemplateStr", "Interpolation"}
if sys.version_info < (3, 11):
    OF_LATER_VERSIONS |= {"TryStar"}
if sys.version_info < (3, 10):
    OF_LATER_VERSIONS |= MATCH_NODES
if sys.version_info < (3, 8):
    OF_LATER_VERSIONS |= NODES_NEW_IN_PYTHON_3_8
if sys.version_info < (3, 6):
    OF_LATER_VERSIONS |= NODES_NEW_IN_PYTHON_3_6

PROGRAM = """
class Target:
    OTHER = 1


class Source:
    @staticmethod
    def less(a, b):  # |less
        return a - b

    UNITS = 2


print(Source.less(1, 2))
"""


def move(files, target="Target"):
    if isinstance(files, str):
        files = {"main.py": files}
    texts = {}
    for path, text in files.items():
        texts[path], selection = strip_markers(re.sub(r"\A\n", "", text))
        if selection is not None:
            request = MoveStaticMemberRequest(path, selection.start, target)
    return move_static_member(request, Workspace.from_texts("/project", texts))


@pytest.mark.skipif(
    sys.version_info < (3, 14), reason="lists the nodes of Python 3.14 and later"
)
def test_the_nodes_that_no_static_method_may_contain():
    """
    Expression
    FunctionType
    Global
    Interactive
    Module
    ParamSpec
    TypeAlias
    TypeIgnore
    TypeVar
    TypeVarTuple
    """
    verify_inline(
        "\n".join(sorted(names_of_concrete_node_classes() - set(STATIC_METHOD_NODES)))
    )


def test_the_statements_that_no_class_body_may_contain():
    """
    Assert
    AsyncFor
    AsyncWith
    Break
    Continue
    Delete
    For
    Global
    Match
    Nonlocal
    Raise
    Return
    Try
    TryStar
    TypeAlias
    While
    With
    """
    statements = {
        c.__name__ for c in concrete_node_classes() if issubclass(c, ast.stmt)
    }
    if sys.version_info < (3, 12):
        statements.add("TypeAlias")
    if sys.version_info < (3, 11):
        statements.add("TryStar")
    if sys.version_info < (3, 10):
        statements.add("Match")
    verify_inline("\n".join(sorted(statements - set(CLASS_BODY_STATEMENTS))))


def test_every_entry_of_the_allow_lists_is_a_real_node():
    listed = (
        set(ATTRIBUTE_VALUE_NODES)
        | set(STATIC_METHOD_NODES)
        | set(CLASS_BODY_STATEMENTS)
    )
    assert listed - names_of_concrete_node_classes() <= OF_LATER_VERSIONS


def test_every_node_class_is_refused_unless_it_is_on_the_list():
    for node_class in concrete_node_classes():
        node = node_class.__new__(node_class)
        assert (unsupported_syntax_in_method(node) is None) == (
            node_class.__name__ in STATIC_METHOD_NODES
        ), node_class
        if node_class.__name__ not in ATTRIBUTE_VALUE_NODES:
            assert unsupported_value(node) is node


def test_syntax_that_a_later_python_adds_is_refused():
    class NewStatement(ast.stmt):
        _fields = ()

    [class_node] = ast.parse("class C:\n    if x:\n        pass\n").body
    class_node.body[0].orelse = [NewStatement()]
    assert type(unsupported_class_body_statement(class_node)) is NewStatement
    assert type(unsupported_syntax_in_method(class_node)) is NewStatement


@pytest.mark.parametrize(
    "value",
    [
        "1",
        "-1.5",
        "'a'",
        "(1, (2, -3))",
        "[1, [2]]",
        "{1, (2, 3)}",
        "{'a': [1], (1, 2): {3}}",
        "None",
        "...",
    ],
)
def test_values_that_can_move(value):
    assert unsupported_value(syntax_trees.parse(value, mode="eval").body) is None


@pytest.mark.parametrize(
    "value",
    [
        "x",
        "f()",
        "-'a'",
        "-(1, 2)",
        "~1",
        "{[]: 1}",
        "{[1]}",
        "{(1, [])}",
        "{**{}}",
        "[*(1, 2)]",
        "1 + 2",
        *(["f'a'"] if sys.version_info >= (3, 6) else []),
    ],
)
def test_values_that_cannot_move(value):
    assert unsupported_value(syntax_trees.parse(value, mode="eval").body) is not None


def test_without_a_bug_the_result_is_accepted():
    assert isinstance(move(PROGRAM), Success)


@pytest.mark.parametrize(
    ("right", "wrong"),
    [
        ("a - b", "b - a"),
        ("a, b", "b, a"),
        ("def less", "def more"),
        ("    @staticmethod\n", ""),
    ],
)
def test_a_changed_member_is_refused(monkeypatch, right, wrong):
    generate_edits = module._Move._edits

    def edits_with_a_bug(self, *arguments):
        edits = generate_edits(self, *arguments)
        changed = [
            type(e)(e.file, e.start, e.end, e.new_text.replace(right, wrong))
            for e in edits
        ]
        assert changed != edits
        return changed

    monkeypatch.setattr(module._Move, "_edits", edits_with_a_bug)
    assert move(PROGRAM).reasons[0].code == "internal-verification-failed"


def test_a_name_that_means_something_else_in_the_target_module_is_refused_by_the_verification_too(
    monkeypatch,
):
    files = {
        "main.py": "import target\nfrom lib import Source\n\nprint(Source.get())\n",
        "lib.py": "class Source:\n    @staticmethod\n    def get():  # |get\n        return round(1.5)\n\n    UNITS = 2\n",
        "target.py": "def round(number):\n    return 0\n\n\nclass Target:\n    OTHER = 1\n",
    }
    assert move(files, "target.Target").reasons[0].code == "member-not-movable"
    monkeypatch.setattr(
        module._Move, "_check_module_means_the_same_to", lambda self, method: None
    )
    assert (
        move(files, "target.Target").reasons[0].code == "internal-verification-failed"
    )


@pytest.mark.skipif(
    sys.version_info < (3, 15), reason="lazy imports are new in Python 3.15"
)
def test_a_lazy_import_of_the_target_module_is_refused():
    files = {
        "main.py": "lazy from target import Target\nfrom lib import Source\n\nprint(Source.LIMIT)\n",
        "lib.py": "class Source:\n    LIMIT = 1  # |LIMIT\n    UNITS = 2\n",
        "target.py": "print('target runs')\n\n\nclass Target:\n    OTHER = 1\n",
    }
    assert move(files, "target.Target").reasons[0].code == "syntax-not-supported"
