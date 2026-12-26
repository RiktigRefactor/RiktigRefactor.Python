"""Extract Variable with `allowAttributeReads`: the user vouches that attribute reads give the same value each time."""

from __future__ import annotations

import sys
import textwrap

import pytest
from running_python import save_the_running_version_for
from test_mcp import call, result_of

from riktigrefactor import cli
from riktigrefactor.extract_variable import extract_variable
from riktigrefactor.protocol import (
    ExtractVariableRequest,
    Position,
    Refused,
    Success,
)
from riktigrefactor.workspace import Workspace

WALRUS = pytest.mark.skipif(sys.version_info < (3, 8), reason="new in Python 3.8")


def extracted(program: str, expression: str, **options: bool):
    """The result for every occurrence of the expression, with the first one that the program has selected."""
    workspace = Workspace.from_texts(".", {"_main.py": program})
    start = program.index(expression)
    location = workspace.file("_main.py").location_of_offsets(
        start, start + len(expression)
    )
    options = {"allow_attribute_reads": True, "all_occurrences": True, **options}
    return extract_variable(
        ExtractVariableRequest(
            "_main.py",
            location.start,
            location.end,
            "value",
            experimental=True,
            **options,
        ),
        workspace,
    )


def program_with(middle: str, expression: str = "item.name") -> str:
    body = textwrap.indent(middle, "    ")
    return (
        "def f(item, other, log):\n"
        f"    log({expression})\n{body}\n    return {expression}\n"
    )


def is_accepted(middle: str, expression: str = "item.name", **options: bool) -> bool:
    result = extracted(program_with(middle, expression), expression, **options)
    if isinstance(result, Success):
        assert result.replaced_occurrences == 2
        assert [warning.code for warning in result.warnings] == [
            "attribute-reads-assumed"
        ]
    else:
        assert "expression-not-stable" in [reason.code for reason in result.reasons]
    return isinstance(result, Success)


@pytest.mark.parametrize(
    "middle",
    [
        "log(item)",
        "item.update()",
        "item.quality = item.quality - 1",
        "other.name = 'x'",
        "del item.quality",
        "item.owner.name = 'x'",
        "setattr(item, 'quality', 1)",
        "setattr(other, log(), 1)",
        "if other > item:\n    print(item)",
        "with other:\n    pass",
        "other = item\nother.quality = 1",
    ],
)
def test_the_user_vouches_for_what_the_code_in_between_does(middle):
    assert is_accepted(middle)
    assert not is_accepted(middle, allow_attribute_reads=False)


@pytest.mark.parametrize(
    "middle",
    [
        "item.name = 'x'",
        "item.name += 'x'",
        "item.name, a = 'x', 1",
        "del item.name",
        "for item.name in other:\n    pass",
        "with other as item.name:\n    pass",
        "if other:\n    item.name = 'x'",
        "setattr(item, 'name', 'x')",
        "setattr(item, other, 'x')",
        "delattr(item, 'name')",
        "item.__setattr__('name', 'x')",
        "object.__setattr__(item, 'name', 'x')",
        "item.__dict__['name'] = 'x'",
        "item.__dict__.update(other)",
        "vars(item)['name'] = 'x'",
        "item.__class__ = other",
        "same = item\nsame.name = 'x'",
        "same = item if other else None\nsame.name = 'x'",
        "same, a = item, 1\nsame.name = 'x'",
        "other.item = item\nother.item.name = 'x'",
        "def rename():\n    item.name = 'x'\nrename()",
        "rename = lambda: setattr(item, 'name', 'x')\nrename()",
        "item = other",
        "del item",
        "for item in other:\n    pass",
        "def rebind():\n    nonlocal item\n    item = other\nrebind()",
        pytest.param("log(item := other)", marks=WALRUS),
        pytest.param("(same := item).name = 'x'", marks=WALRUS),
    ],
)
def test_a_visible_change_is_still_refused(middle):
    assert not is_accepted(middle)
    assert not is_accepted(middle, allow_fewer_evaluations=True)


@pytest.mark.parametrize(
    ("before", "middle", "expected"),
    [
        ("d = vars(item)", "d['name'] = 'x'", False),
        ("d = item.__dict__", "d.update(name='x')", False),
        ("d = e = vars(item)", "e['name'] = 'x'", False),
        ("same = item\nd = vars(same)", "d['name'] = 'x'", False),
        ("d = [vars(item)]", "d[0]['name'] = 'x'", False),
        ("d = getattr(item, '__dict__')", "d['name'] = 'x'", False),
        ("d = item.__getattribute__('__dict__')", "d['name'] = 'x'", False),
        ("d = attrgetter('__dict__')(item)", "d['name'] = 'x'", False),
        ("get = vars\nd = get(item)", "d['name'] = 'x'", False),
        ("put = vars(item).update", "put(name='x')", False),
        ("d = vars(item).__ior__({})", "d['name'] = 'x'", False),
        ("keep(vars(item))", "log()", False),
        ("def put(d=vars(item)):\n    d['name'] = 'x'", "put()", False),
        ("for d in (item.__dict__,):\n    pass", "d['name'] = 'x'", False),
        ("d = vars(other)", "d['name'] = 'x'", True),
        ("d = vars(item)['name']", "log(d)", True),
        ("d = vars(item).get('name')", "log(d)", True),
        ("d = 'name' in vars(item)", "log(d)", True),
        ("vars(item)['name'] = 'x'", "log()", True),
        ("same, *rest = item, 1, 2", "same.name = 'x'", False),
        ("*rest, same = 1, 2, item", "same.name = 'x'", False),
        ("a, *rest, same = 1, item", "same.name = 'x'", False),
        ("a, (same, *rest) = 1, (item, 2)", "same.name = 'x'", False),
        ("same, *rest = [item, *other]", "same.name = 'x'", False),
        ("a, same = [*other, item]", "same.name = 'x'", False),
        ("a, same, b = [*other, item, 1]", "same.name = 'x'", False),
        ("a, same, *b = [*other, item, 1]", "same.name = 'x'", False),
        ("same, *rest = other, item, 2", "same.name = 'x'", True),
        ("item.a = item.b = item", "item.a.b.a.b.a.b.a.b.a.b.name = 'x'", False),
        ("item.a = item.b = item", "item.a.b.a.b.a.b.a.b.a.b.size = 'x'", True),
        ("item.a = other", "item.a.a.a.a.a.a.a.a.a.a.name = 'x'", True),
    ],
)
def test_other_ways_to_the_object_from_before_the_first_read(before, middle, expected):
    program = program_with(middle).replace(
        "    log(item.name)\n",
        textwrap.indent(before, "    ") + "\n    log(item.name)\n",
    )

    assert isinstance(extracted(program, "item.name"), Success) == expected


def test_many_names_of_the_object():
    names = "".join(f"    n{i} = item\n" for i in range(300))
    program = (
        "def f(item, log):\n"
        + names
        + ("    log(item.name)\n    n299.name = 1\n    log(item.name)\n")
    )

    assert isinstance(extracted(program, "item.name"), Refused)


def test_going_along_a_list_of_nodes():
    program = (
        "def f(node, log):\n    while node is not None:\n        a = node.name\n        log(a)\n"
        "        b = node.name\n        node = node.next\n"
    )

    assert isinstance(extracted(program, "node.name"), Success)
    assigning = program.replace("log(a)", "node.next.next.name = 1")
    assert isinstance(extracted(assigning, "node.name"), Refused)


@pytest.mark.parametrize("kept", ["same = config", "D = vars(config)"])
def test_another_way_to_a_global_object(kept):
    program = (
        f"config = make()\n{kept}\n\n\ndef f(log):\n    a = config.debug\n    same.debug = 1\n"
        "    return a, config.debug\n"
    )

    assert isinstance(extracted(program, "config.debug"), Refused)


@pytest.mark.skipif(sys.version_info < (3, 10), reason="new in Python 3.10")
def test_a_pattern_that_takes_the_dictionary():
    program = program_with("d['name'] = 1").replace(
        "    log(",
        "    match item:\n        case object(__dict__=d):\n            pass\n    log(",
        1,
    )

    assert isinstance(extracted(program, "item.name"), Refused)


@pytest.mark.parametrize(
    ("middle", "expected"),
    [
        ("self.order.total = 1", False),
        ("self.order = other", False),
        ("order = self.order\norder.total = 1", False),
        ("self.total = 1", True),
        ("self.order.tax = 1", True),
        ("other.order.total = 1", True),
    ],
)
def test_each_attribute_of_a_longer_expression(middle, expected):
    program = program_with(middle, "self.order.total").replace("(item,", "(self,")

    assert isinstance(extracted(program, "self.order.total"), Success) == expected


@pytest.mark.parametrize(
    "expression",
    [
        "item.name()",
        "item.names[0]",
        "item[0].name",
        "item().name",
        "item.price * 2",
        "len(item.name)",
        "(item.a or item.b)",
    ],
)
def test_the_option_vouches_for_nothing_but_attribute_reads(expression):
    for options in ({}, {"allow_fewer_evaluations": True}):
        with_option = extracted(
            program_with("other()", expression), expression, **options
        )
        without = extracted(
            program_with("other()", expression),
            expression,
            allow_attribute_reads=False,
            **options,
        )

        assert isinstance(with_option, Refused)
        assert with_option == without


@pytest.mark.parametrize(
    ("last", "expected"),
    [
        ("item.name = item.name.strip()", True),
        ("while other:\n    item.name = item.name.strip()", False),
        ("for i in other:\n    log(item.name)\n    item.name = i", False),
        ("return log(item.name), setattr(item, 'name', 1)", True),
    ],
)
def test_an_assignment_after_the_last_occurrence(last, expected):
    program = "def f(item, other, log):\n    log(item.name)\n" + textwrap.indent(
        last, "    "
    )

    assert isinstance(extracted(program + "\n", "item.name"), Success) == expected


def test_an_occurrence_that_cannot_be_replaced_is_never_skipped():
    program = program_with("late = lambda: item.name")

    assert [r.code for r in extracted(program, "item.name").reasons] == [
        "occurrence-not-supported"
    ]


@pytest.mark.parametrize(
    ("setup", "expected"),
    [
        ("config = make()", True),
        ("config = make()\nconfig = other()", False),
        (
            "config = make()\n\n\ndef reload():\n    global config\n    config = 1",
            False,
        ),
    ],
)
def test_an_object_in_a_global(setup, expected):
    program = f"{setup}\n\n\ndef f(log):\n    log(config.debug)\n    log()\n    return config.debug\n"

    assert isinstance(extracted(program, "config.debug"), Success) == expected


def test_an_object_of_the_function_around():
    program = (
        "def f(self, log):\n    def g():\n        a = self.name\n        log(a)\n        return self.name\n"
        "    return g\n"
    )

    assert isinstance(extracted(program, "self.name"), Success)
    program = program.replace("    return g\n", "    self = log\n    return g\n")
    assert isinstance(extracted(program, "self.name"), Refused)


@pytest.mark.parametrize("options", [{}, {"allow_fewer_evaluations": True}])
def test_the_refusal_names_the_option(options):
    refused = extracted(
        program_with("log()"), "item.name", allow_attribute_reads=False, **options
    )

    assert "allowAttributeReads (--allow-attribute-reads)" in (
        refused.reasons[0].suggestion
    )


def test_the_refusal_does_not_name_the_option_where_it_does_not_help():
    refused = extracted(
        program_with("item.name = 1"), "item.name", allow_attribute_reads=False
    )

    assert "allowAttributeReads" not in str([r.suggestion for r in refused.reasons])


def run(tmp_path, *arguments: str) -> int:
    (tmp_path / "main.py").write_text(program_with("log(item)"))
    return cli.main(
        [
            "extract-variable",
            "--experimental",
            *("--workspace", str(tmp_path), "--file", "main.py"),
            *("--range", "2:9-2:18", "--new-name", "value", *arguments),
        ]
    )


def test_places_that_are_given_one_by_one(tmp_path, capsys):
    also = ["--also", "4:12-4:21"]
    assert run(tmp_path, *also) == cli.EXIT_REFUSED
    assert "--allow-attribute-reads" in capsys.readouterr().err
    assert run(tmp_path, *also, "--allow-attribute-reads") == 0


def test_the_commit_message_names_the_option_and_the_warning(tmp_path, capsys):
    assert run(tmp_path, "--all", "--allow-attribute-reads", "--commit-message") == 0
    printed = capsys.readouterr().out
    assert "! r Extract Variable `value` in `f`" in printed
    assert (
        "Behavior may change: relied on allowAttributeReads; warned attribute-reads-assumed."
        in printed
    )


def test_the_option_through_mcp(tmp_path):
    (tmp_path / "main.py").write_text(program_with("log(item)"))
    save_the_running_version_for(tmp_path)
    arguments = {
        "workspace": str(tmp_path),
        "location": {"file": "main.py", "selectionPattern": r"log\((item\.name)\)"},
        "options": {
            "newName": "value",
            "allOccurrences": True,
            "allowAttributeReads": True,
            "experimental": True,
        },
    }

    result = result_of(call(1, "extract_variable", arguments))["structuredContent"]

    assert result["status"] == "success"
    assert result["replacedOccurrences"] == 2


def test_the_option_in_a_json_request():
    start = Position(2, 9)
    request = ExtractVariableRequest(
        "main.py", start, start, "value", allow_attribute_reads=True
    )

    assert request.to_json(".")["options"]["allowAttributeReads"] is True
