import ast

import pytest

from riktigrefactor.matching_nodes import MatchingNodes


def test_the_copy_of_a_node_is_found_after_the_copy_changes():
    tree = ast.parse("first()\nsecond()")
    matching = MatchingNodes()
    copied = matching.add_copy_of(tree)
    del copied.body[0]

    assert matching.of(tree.body[1]) is copied.body[0]


def test_nodes_of_several_trees_are_found():
    one, other = ast.parse("one()"), ast.parse("other()")
    matching = MatchingNodes()
    copies = [matching.add_copy_of(one), matching.add_copy_of(other)]

    assert [matching.of(one), matching.of(other)] == copies


def test_trees_of_different_shapes_do_not_match():
    with pytest.raises(ValueError, match="different lengths"):
        MatchingNodes().add(ast.parse("call()"), ast.parse("call(argument)"))
