"""Code that reads `f_locals` of a frame counts for a local variable unless it spells the names of other variables."""

from __future__ import annotations

import sys
from textwrap import dedent

import pytest
from program_runner import run_program
from test_cases import write_tree

from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.semantics import Symbol, SymbolKind, analyze_workspace
from riktigrefactor.workspace import Workspace

PROGRAMS_THAT_SEE_THE_VARIABLE = {
    "a read of the frame": """\
        import sys
        def show(VARIABLE):
            return sys._getframe().f_locals["value"]
        """,
    "a read of the frame through a variable": """\
        import sys
        def show(VARIABLE):
            names = sys._getframe().f_locals
            return names["value"]
        """,
    "a computed read of the frame": """\
        import sys
        def show(VARIABLE):
            names = sys._getframe().f_locals
            return names["self"] if "self" in names else names["val" + "ue"]
        """,
    "a read of the frame through two variables": """\
        import sys
        def show(VARIABLE):
            names = sys._getframe().f_locals
            others = names
            return others["value"]
        """,
    "a read of the frame in a nested function": """\
        import sys
        def show(VARIABLE):
            names = sys._getframe().f_locals
            def read(name):
                return names[name]
            return read("value")
        """,
    "a read of the frame through locals": """\
        import sys
        def show(VARIABLE):
            names = sys._getframe().f_locals
            return locals()["names"]["value"]
        """,
    "a default that gives all the variables": """\
        import sys
        def show(VARIABLE):
            names = sys._getframe().f_locals
            return names.get("self", names)["value"]
        """,
    "a read of the frame in an assignment expression": """\
        import sys
        def show(VARIABLE):
            return (names := sys._getframe().f_locals) and names["value"]
        """,
    "a read of the frame by getattr": """\
        import sys
        def show(VARIABLE):
            return getattr(sys._getframe(), "f_locals")["value"]
        """,
    "a read of the frame that computes the name": """\
        import sys
        def read(frame, names=None):
            names = frame.f_locals
            for name in names:
                return names.get(name)
        def show(VARIABLE):
            return read(sys._getframe()) if "value" in sys._getframe().f_locals else 0
        """,
}


def _tree(program: str, name: str) -> dict[str, str]:
    call = "print(show(1))\nassert show(1) == 1\n"
    return {"main.py": dedent(program).replace("VARIABLE", name) + call}


def _what_may_see_the_variable(directory, variable):
    workspace = Workspace.load(directory)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    [symbol] = {
        occurrence.symbol
        for occurrence in context.bindings.occurrences
        if occurrence.source_name == variable and occurrence.role == "parameter"
    }
    return list(find_dynamic_access(context, [symbol], "amount"))


@pytest.mark.parametrize("name", PROGRAMS_THAT_SEE_THE_VARIABLE)
def test_code_that_may_see_the_variable_is_found(name, tmp_path):
    program = PROGRAMS_THAT_SEE_THE_VARIABLE[name]
    if ":=" in program and sys.version_info < (3, 8):
        pytest.skip("Python 3.7 has no assignment expressions")
    write_tree(tmp_path / "before", _tree(program, "value"))
    write_tree(tmp_path / "renamed", _tree(program, "amount"))
    outcome = run_program(tmp_path / "before")
    assert outcome.passed, outcome.output
    assert not run_program(tmp_path / "renamed").passed

    assert _what_may_see_the_variable(tmp_path / "before", "value")


PROGRAMS_THAT_DO_NOT = {
    "a read of another name in a frame": """\
        import sys
        def caller():
            return sys._getframe(1).f_locals["self"]
        def show(value):
            return value
        """,
    "reads of other names through a variable": """\
        import sys
        def caller():
            names = sys._getframe(1).f_locals
            return "self" in names and names["self"] or names.get("cls")
        def show(value):
            return value
        """,
}


@pytest.mark.parametrize("name", PROGRAMS_THAT_DO_NOT)
def test_code_that_asks_for_other_variables_is_not_found(name, tmp_path):
    write_tree(tmp_path, {"main.py": dedent(PROGRAMS_THAT_DO_NOT[name])})

    assert _what_may_see_the_variable(tmp_path, "value") == []


@pytest.mark.parametrize("new_name", ["self", "__self"])
def test_a_new_name_that_a_frame_is_asked_for_is_found(new_name, tmp_path):
    program = PROGRAMS_THAT_DO_NOT["a read of another name in a frame"]
    write_tree(tmp_path, {"main.py": dedent(program)})
    workspace = Workspace.load(tmp_path)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    [symbol] = {
        occurrence.symbol
        for occurrence in context.bindings.occurrences
        if occurrence.role == "parameter"
    }

    assert list(find_dynamic_access(context, [symbol], new_name))


def test_a_module_that_a_frame_gives_counts_for_its_globals(tmp_path):
    write_tree(
        tmp_path,
        {
            "prices.py": "def total():\n    return 1\n",
            "main.py": dedent(
                """\
                import sys
                def read():
                    return sys._getframe(1).f_locals["prices"].total()
                def show():
                    import prices
                    return read()
                assert show() == 1
                """
            ),
        },
    )
    assert run_program(tmp_path).passed
    workspace = Workspace.load(tmp_path)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    total = Symbol(SymbolKind.BINDING, "prices", (), "total")
    assert total in {occurrence.symbol for occurrence in context.bindings.occurrences}

    assert list(find_dynamic_access(context, [total], "amount"))


CHANGES_OF_ANOTHER_VARIABLE = {
    "an assignment": 'sys._getframe(1).f_locals["price"] = 2',
    "an assignment through a variable": (
        'names = sys._getframe(1).f_locals; names["price"] = 2'
    ),
    "an augmented assignment": 'sys._getframe(1).f_locals["price"] += 1',
    "a deletion": 'del sys._getframe(1).f_locals["price"]',
    "pop": 'sys._getframe(1).f_locals.pop("price")',
    "setdefault": 'sys._getframe(1).f_locals.setdefault("price", 2)',
    "a listing of the names": "print(list(sys._getframe(1).f_locals.keys()))",
}


@pytest.mark.parametrize("name", CHANGES_OF_ANOTHER_VARIABLE)
def test_code_that_changes_or_lists_the_variables_of_a_frame_is_found(name, tmp_path):
    """Inline Variable of `value` in `value = price; change(); return value` would read the changed `price`."""
    program = f"""\
import sys
def change():
    {CHANGES_OF_ANOTHER_VARIABLE[name]}
def show(value):
    return value
"""
    write_tree(tmp_path, {"main.py": program})

    assert _what_may_see_the_variable(tmp_path, "value")
