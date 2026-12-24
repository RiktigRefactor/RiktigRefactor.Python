"""Extract Non-capturing Lambda / IIFE accepts only syntax that its allow-list has a reason for."""

import ast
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

from riktigrefactor.extract_iife import extract_iife
from riktigrefactor.extract_iife_allow_list import (
    ENCLOSING_POSITIONS,
    SELECTED_NODES,
    unsupported_position_around,
    unsupported_syntax_in,
)
from riktigrefactor.markers import strip_markers
from riktigrefactor.protocol import ExtractIifeRequest, Refused
from riktigrefactor.source_statements import parent_map
from riktigrefactor.workspace import Workspace


def refusal_code(source):
    text, selection = strip_markers(source)
    workspace = Workspace.from_texts("/project", {"main.py": text})
    result = extract_iife(
        ExtractIifeRequest("main.py", selection.start, selection.end), workspace
    )
    assert isinstance(result, Refused), result
    return result.reasons[0].code


@pytest.mark.skipif(
    sys.version_info < (3, 14), reason="lists the nodes of Python 3.14 and later"
)
def test_the_nodes_that_no_selection_may_contain():
    """
    Expression
    FunctionType
    Global
    Interactive
    Module
    Nonlocal
    ParamSpec
    TypeAlias
    TypeIgnore
    TypeVar
    TypeVarTuple
    """
    refused = names_of_concrete_node_classes() - set(SELECTED_NODES)
    verify_inline("\n".join(sorted(refused)))


def test_every_entry_of_the_allow_lists_is_a_real_node_or_field():
    known = {c.__name__: c for c in concrete_node_classes()}
    of_later_versions = {"TemplateStr", "Interpolation"}
    if sys.version_info < (3, 11):
        of_later_versions.add("TryStar")
    if sys.version_info < (3, 10):
        of_later_versions |= MATCH_NODES
    if sys.version_info < (3, 8):
        of_later_versions |= NODES_NEW_IN_PYTHON_3_8
    if sys.version_info < (3, 6):
        of_later_versions |= NODES_NEW_IN_PYTHON_3_6
    assert set(SELECTED_NODES) - set(known) <= of_later_versions
    for position in ENCLOSING_POSITIONS:
        class_name, field = position.split(".")
        if class_name in of_later_versions - set(known):
            continue
        assert field in known[class_name]._fields, position


def test_syntax_that_a_later_python_adds_is_refused():
    class NewExpression(ast.expr):
        _fields = ("value",)

    tree = ast.parse("a + b")
    tree.body[0].value.right = NewExpression(value=ast.Constant(1))
    assert type(unsupported_syntax_in(tree.body[0])) is NewExpression


def test_a_position_that_a_later_python_adds_is_refused():
    class NewStatement(ast.stmt):
        _fields = ("condition",)

    name = ast.Name("a", ast.Load())
    tree = ast.Module(body=[NewStatement(condition=name)], type_ignores=[])
    assert (
        unsupported_position_around(parent_map(tree), name) == "NewStatement.condition"
    )


def test_every_node_class_is_refused_unless_it_is_on_the_list():
    for node_class in concrete_node_classes():
        is_allowed = unsupported_syntax_in(node_class.__new__(node_class)) is None
        assert is_allowed == (node_class.__name__ in SELECTED_NODES), node_class


@pytest.mark.skipif(
    sys.version_info < (3, 15), reason="lazy imports are new in Python 3.15"
)
def test_a_lazy_import_is_refused():
    assert (
        refusal_code("lazy import json  # [lazy import json]\n")
        == "declaration-escapes"
    )
