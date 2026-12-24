"""Rename accepts only names, uses of names, and syntax that its allow-list has a reason for."""

import ast
import sys

import pytest
from syntax_tree_classes import (
    MATCH_NODES,
    NODES_NEW_IN_PYTHON_3_6,
    NODES_NEW_IN_PYTHON_3_8,
    concrete_node_classes,
    names_of_concrete_node_classes,
)

from riktigrefactor.markers import strip_markers
from riktigrefactor.protocol import Refused, RenameRequest
from riktigrefactor.rename import rename
from riktigrefactor.rename_allow_list import (
    ROLES_OF_A_RENAMED_NAME,
    SCOPES_WITH_RENAMEABLE_NAMES,
    SYNTAX_THAT_SPELLS_NAMES,
    SYNTAX_WITHOUT_NAMES_OF_ITS_OWN,
    syntax_not_understood_in,
)
from riktigrefactor.semantics import OccurrenceRole, ScopeKind
from riktigrefactor.workspace import Workspace

OF_LATER_VERSIONS = {"TemplateStr", "Interpolation"}
if sys.version_info < (3, 12):
    OF_LATER_VERSIONS |= {"ParamSpec", "TypeAlias", "TypeVar", "TypeVarTuple"}
if sys.version_info < (3, 11):
    OF_LATER_VERSIONS |= {"TryStar"}
if sys.version_info < (3, 10):
    OF_LATER_VERSIONS |= MATCH_NODES
if sys.version_info < (3, 8):
    OF_LATER_VERSIONS |= NODES_NEW_IN_PYTHON_3_8
if sys.version_info < (3, 6):
    OF_LATER_VERSIONS |= NODES_NEW_IN_PYTHON_3_6


def test_every_node_class_of_the_running_python_is_listed_once():
    listed = set(SYNTAX_THAT_SPELLS_NAMES) | SYNTAX_WITHOUT_NAMES_OF_ITS_OWN
    assert names_of_concrete_node_classes() <= listed
    assert listed - names_of_concrete_node_classes() <= OF_LATER_VERSIONS
    assert not set(SYNTAX_THAT_SPELLS_NAMES) & SYNTAX_WITHOUT_NAMES_OF_ITS_OWN


@pytest.mark.skipif(
    sys.version_info < (3, 13), reason="the types of fields are new in Python 3.13"
)
def test_the_nodes_that_hold_identifiers_are_those_listed():
    holds_text_that_is_not_a_name = {"type_comment", "kind", "tag"}
    holding_identifiers = {
        node_class.__name__
        for node_class in concrete_node_classes()
        for field, field_type in getattr(node_class, "_field_types", {}).items()
        if "str" in str(field_type) and field not in holds_text_that_is_not_a_name
    }
    assert holding_identifiers == set(SYNTAX_THAT_SPELLS_NAMES)


def test_every_role_and_every_scope_that_binds_names_has_a_decision():
    assert set(OccurrenceRole) == set(ROLES_OF_A_RENAMED_NAME)
    binds_no_names = {ScopeKind.TYPE_ALIAS_VALUE, ScopeKind.ANNOTATION}
    assert set(ScopeKind) - set(SCOPES_WITH_RENAMEABLE_NAMES) - binds_no_names == {
        ScopeKind.CLASS
    }


def test_syntax_that_a_later_python_adds_is_refused(monkeypatch):
    class NewStatement(ast.stmt):
        _fields = ("name",)

    text, selection = strip_markers("def f(a):  # |a\n    return a\n")
    workspace = Workspace.from_texts(
        "/project", {"main.py": text, "other.py": "x = 1\n"}
    )
    workspace.files["other.py"].tree.body.append(NewStatement(name="a"))
    assert (
        type(syntax_not_understood_in(workspace.files["other.py"].tree)) is NewStatement
    )
    monkeypatch.setattr(
        "riktigrefactor.rename.analyze_workspace", lambda workspace: None
    )
    result = rename(RenameRequest("main.py", selection.start, "b"), workspace)
    assert isinstance(result, Refused)
    assert result.reasons[0].code == "syntax-not-supported"


@pytest.mark.parametrize(
    "missing", sorted(SYNTAX_WITHOUT_NAMES_OF_ITS_OWN & {"Call", "Lambda"})
)
def test_syntax_that_is_not_listed_is_refused(monkeypatch, missing):
    monkeypatch.setattr(
        "riktigrefactor.rename_allow_list.SYNTAX_WITHOUT_NAMES_OF_ITS_OWN",
        SYNTAX_WITHOUT_NAMES_OF_ITS_OWN - {missing},
    )
    assert type(syntax_not_understood_in(ast.parse("f(lambda: 1)"))).__name__ == missing
