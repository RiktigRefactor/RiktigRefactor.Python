import itertools
import json
from dataclasses import replace

import pytest
from inline_approval import (
    verify_inline,
    with_the_error_wording_of_the_latest_python,
)

from riktigrefactor import batch
from riktigrefactor.batch import (
    BatchRequestError,
    BatchStatus,
    parse_actions,
    run_actions_together,
    run_batch,
)
from riktigrefactor.protocol import Reason, Refused, Success
from riktigrefactor.workspace import Workspace

PROGRAM = "def f(a, b):\n    return a - b\n\n\ndef g(x, y):\n    return x * y\n"


def rename(line, column, new_name, file="main.py"):
    position = {"line": line, "column": column}
    return {
        "refactoring": "rename",
        "location": {"file": file, "start": position, "end": position},
        "options": {"newName": new_name},
    }


def extract(start, end, file="main.py"):
    location = {
        "file": file,
        "start": {"line": start[0], "column": start[1]},
        "end": {"line": end[0], "column": end[1]},
    }
    return {"refactoring": "extract-iife", "location": location, "options": {}}


def run(requests, text=PROGRAM, best_effort=False):
    workspace = Workspace.from_texts("/project", {"main.py": text})
    actions = parse_actions("\n".join(json.dumps(request) for request in requests))
    return workspace, run_actions_together(actions, workspace, best_effort=best_effort)


def test_run_batch_is_switched_off():
    workspace = Workspace.from_texts("/project", {"main.py": PROGRAM})
    actions = parse_actions(json.dumps(rename(1, 7, "c")))

    with pytest.raises(BatchRequestError, match="batch is switched off for now"):
        run_batch(actions, workspace)


def new_text(workspace, result):
    return workspace.apply_edits(result.edits).get(
        "main.py", workspace.files["main.py"].text
    )


def codes(result):
    return [
        action.result.reasons[0].code
        if isinstance(action.result, Refused)
        else "success"
        for action in result.actions
    ]


def test_renames_to_one_name_in_different_scopes_do_not_conflict():
    """
    def f(n, b):
        return n - b


    def g(n, y):
        return n * y
    """
    workspace, result = run([rename(1, 7, "n"), rename(5, 7, "n")])
    assert result.status == BatchStatus.SUCCESS
    verify_inline(new_text(workspace, result))


def test_renames_to_one_name_in_one_scope_conflict_and_name_the_other_line():
    """
    def f(c, b):
        return c - b


    def g(x, y):
        return x * y
    """
    workspace, result = run([rename(1, 7, "c"), rename(1, 10, "c")], best_effort=True)
    assert codes(result) == ["success", "batch-semantic-conflict"]
    assert result.actions[1].conflicts_with == (1,)
    assert result.status == BatchStatus.PARTIAL
    verify_inline(new_text(workspace, result))


def test_atomic_batch_with_a_conflict_has_no_edits_but_reports_each_action():
    workspace, result = run([rename(1, 7, "c"), rename(1, 10, "c")])
    assert result.status == BatchStatus.REFUSED
    assert result.edits == ()
    assert isinstance(result.actions[0].result, Success)
    assert result.actions[0].result.edits


def test_a_lone_rename_that_collides_keeps_its_own_refusal():
    workspace, result = run([rename(1, 7, "b")])
    assert codes(result) == ["binding-would-change"]


def test_a_swap_with_an_unrelated_collision_still_succeeds():
    """
    def f(b, a):
        return b - a


    def g(x, y):
        return x * y
    """
    workspace, result = run(
        [rename(1, 7, "b"), rename(1, 10, "a"), rename(5, 7, "y")], best_effort=True
    )
    assert codes(result) == ["success", "success", "binding-would-change"]
    verify_inline(new_text(workspace, result))


def test_an_action_refused_alone_keeps_its_own_code():
    workspace, result = run(
        [rename(3, 1, "z"), extract((2, 12), (2, 17))], best_effort=True
    )
    assert codes(result) == ["no-symbol", "success"]


def test_overlapping_actions_refuse_the_later_one():
    workspace, result = run([rename(1, 7, "p"), rename(2, 12, "q")])
    assert codes(result) == ["success", "batch-edits-overlap"]
    assert result.actions[1].conflicts_with == (1,)


def test_a_rename_inside_an_extraction_is_used_by_it():
    """
    def f(first, b):
        return (lambda first, b: first - b)(first, b)


    def g(x, y):
        return x * y
    """
    workspace, result = run([rename(1, 7, "first"), extract((2, 12), (2, 17))])
    assert result.status == BatchStatus.SUCCESS
    verify_inline(new_text(workspace, result))
    rename_result, extract_result = (action.result for action in result.actions)
    assert all(edit.start.line == 1 for edit in rename_result.edits)
    assert len(extract_result.edits) == 1


def test_an_extraction_after_renames_listed_out_of_file_order_uses_the_new_names():
    """
    def f(first, b):
        return (lambda first, b: first - b)(first, b)


    def g(second, y):
        return second * y
    """
    workspace, result = run(
        [rename(5, 7, "second"), rename(1, 7, "first"), extract((2, 12), (2, 17))]
    )
    assert result.status == BatchStatus.SUCCESS
    verify_inline(new_text(workspace, result))


def test_actions_without_interactions_give_the_same_result_in_any_order():
    requests = [
        rename(1, 7, "first"),
        extract((2, 12), (2, 17)),
        extract((6, 12), (6, 17)),
        rename(5, 10, "z"),
    ]
    results = set()
    for permutation in itertools.permutations(requests):
        workspace, result = run(list(permutation))
        assert result.status == BatchStatus.SUCCESS
        results.add(new_text(workspace, result))
    assert len(results) == 1


def test_an_extraction_that_refuses_after_the_other_edits_conflicts_with_them(
    monkeypatch,
):
    original = batch.REFACTORINGS_BY_NAME["extract-iife"]

    def refuses_after_edits(request, workspace):
        if "first" in workspace.files["main.py"].text:
            return Refused(
                workspace.root_text, (Reason("possibly-unbound-variable", "no"),)
            )
        return original.run(request, workspace)

    monkeypatch.setitem(
        batch.REFACTORINGS_BY_NAME,
        "extract-iife",
        replace(original, run=refuses_after_edits),
    )
    workspace, result = run(
        [rename(1, 7, "first"), extract((2, 12), (2, 17))], best_effort=True
    )
    assert codes(result) == ["success", "batch-semantic-conflict"]
    assert result.actions[1].conflicts_with == (1,)
    assert "possibly-unbound-variable" in result.actions[1].result.reasons[0].message


def test_an_unknown_refactoring_is_not_implemented():
    workspace, result = run([{"refactoring": "pull-up-member", "location": {}}])
    assert codes(result) == ["not-implemented"]


def test_json_has_one_result_per_line_with_its_line_number():
    """
    {
      "status": "refused",
      "edits": [],
      "warnings": [],
      "results": [
        {
          "line": 1,
          "refactoring": "rename",
          "status": "success",
          "edits": [
            {
              "file": "main.py",
              "start": {
                "line": 1,
                "column": 7
              },
              "end": {
                "line": 1,
                "column": 8
              },
              "newText": "c"
            },
            {
              "file": "main.py",
              "start": {
                "line": 2,
                "column": 12
              },
              "end": {
                "line": 2,
                "column": 13
              },
              "newText": "c"
            }
          ],
          "warnings": [
            {
              "code": "visible-outside-workspace",
              "message": "Code outside the workspace that uses main.f(a=...) would have to use the new name, c.",
              "location": {
                "file": "main.py",
                "start": {
                  "line": 1,
                  "column": 7
                },
                "end": {
                  "line": 1,
                  "column": 8
                }
              }
            }
          ]
        },
        {
          "line": 3,
          "refactoring": "rename",
          "status": "refused",
          "reasons": [
            {
              "code": "batch-semantic-conflict",
              "message": "Together with line 1, the rename would change what a name refers to: main.py does not compile after the edits: duplicate parameter 'c' in function definition (main.py, line 1)",
              "location": {
                "file": "main.py",
                "start": {
                  "line": 1,
                  "column": 10
                },
                "end": {
                  "line": 1,
                  "column": 10
                }
              }
            }
          ],
          "conflictsWith": [
            1
          ]
        }
      ]
    }
    """
    workspace = Workspace.from_texts("/project", {"main.py": PROGRAM})
    text = (
        json.dumps(rename(1, 7, "c")) + "\n\n" + json.dumps(rename(1, 10, "c")) + "\n"
    )
    printed = run_actions_together(parse_actions(text), workspace).to_json()
    del printed["workspaceRoot"]  # platform-specific
    verify_inline(
        with_the_error_wording_of_the_latest_python(json.dumps(printed, indent=2))
    )


@pytest.mark.parametrize(
    "line",
    [
        "not json",
        "[1]",
        '{"refactoring": "rename", "location": {"file": "main.py", "start": {"line": 1, "column": 7}}}',
        '{"refactoring": "extract-iife", "location": {"start": {"line": 1, "column": 7}}}',
        '{"refactoring": "rename", "location": {"file": "main.py", "start": {"line": "1", "column": 7}}, '
        '"options": {"newName": "n"}}',
    ],
)
def test_a_line_that_is_not_a_request_is_an_error(line):
    with pytest.raises(BatchRequestError, match="line 1"):
        parse_actions(line)


def test_a_request_for_another_workspace_is_an_error(tmp_path):
    workspace = Workspace.from_texts(tmp_path, {"main.py": PROGRAM})
    request = {**rename(1, 7, "n"), "workspace": str(tmp_path / "elsewhere")}
    with pytest.raises(BatchRequestError, match="workspace"):
        parse_actions(json.dumps(request), workspace)
    same = {**rename(1, 7, "n"), "workspace": str(tmp_path)}
    assert len(parse_actions(json.dumps(same), workspace)) == 1


def commit_of(requests, **options):
    _, result = run(requests, **options)
    return result.to_json().get("commit")


def test_a_batch_has_one_commit_message_with_a_trailer_for_each_action():
    commit = commit_of(
        [rename(1, 7, "first"), extract((6, 12), (6, 17)), rename(5, 7, "left")]
    )
    assert commit["subject"] == ". r 3 refactorings: Rename, Extract IIFE"
    assert commit["body"].startswith(
        "Behavior-preserving Rename, Extract IIFE across 1 file(s)"
    )
    assert commit["trailer"].splitlines()[:-1] == [
        'Refactor: rename python main.py:1:7 {"newName":"first"}',
        "Refactor: extract-iife python main.py:6:12-6:17",
        'Refactor: rename python main.py:5:7 {"newName":"left"}',
    ]


def test_the_commit_message_of_a_partial_batch_has_only_the_applied_actions():
    requests = [rename(1, 7, "c"), rename(1, 10, "c")]
    commit = commit_of(requests, best_effort=True)
    assert commit["subject"] == ". r Rename `f.a` -> `f.c`"
    assert commit["trailer"].count("Refactor:") == 1
    assert commit_of(requests) is None


def test_the_commit_message_of_a_batch_names_the_allow_options_that_it_relied_on():
    text = "value = 1\nname = str()\nprint(globals().get(name))\n"
    needed, not_needed = rename(1, 1, "first"), rename(1, 1, "second")
    needed["options"]["allowDynamicAccess"] = True
    commit = commit_of([needed], text=text)
    assert commit["subject"] == "! r Rename `value` -> `first`"
    assert "relied on allowDynamicAccess" in commit["body"]
    not_needed["options"]["allowDynamicAccess"] = True
    assert commit_of([not_needed], text="value = 1\n")["subject"].startswith(". r ")


@pytest.mark.parametrize(
    "request_json, said",
    [
        (rename(1, 7, "c", file="other.py"), "other.py is not a Python file"),
        (rename(99, 1, "c"), "99:1 is not a position"),
        (
            {**rename(1, 7, "c"), "options": {"newName": "c", "force": True}},
            'does not take the option "force"',
        ),
        (
            {
                **rename(1, 7, "c"),
                "options": {"newName": "c", "allowCallerInfoChanges": True},
            },
            "does not take",
        ),
    ],
)
def test_a_request_that_cannot_be_acted_on_stops_the_batch(request_json, said):
    workspace = Workspace.from_texts("/project", {"main.py": PROGRAM})
    with pytest.raises(BatchRequestError, match=said):
        parse_actions(json.dumps(request_json), workspace)
