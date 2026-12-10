import json

from inline_approval import verify_inline

from riktigrefactor.diff import unified_diff
from riktigrefactor.protocol import (
    Location,
    Position,
    Reason,
    RefactoringWarning,
    RefusalError,
    Refused,
    RenameRequest,
    Success,
    TextEdit,
    returning_refusals,
    to_json,
)
from riktigrefactor.workspace import Workspace


def as_json_text(value) -> str:
    return json.dumps(value, indent=2)


def test_success_serializes_to_the_protocol_shape():
    """
    {
      "status": "success",
      "workspaceRoot": "/work",
      "edits": [
        {
          "file": "src/a.py",
          "start": {
            "line": 1,
            "column": 5
          },
          "end": {
            "line": 1,
            "column": 8
          },
          "newText": "count"
        }
      ],
      "warnings": [
        {
          "code": "trivia-moved",
          "message": "moved",
          "location": {
            "file": "src/a.py",
            "start": {
              "line": 1,
              "column": 1
            },
            "end": {
              "line": 1,
              "column": 2
            }
          }
        }
      ]
    }
    """
    edit = TextEdit("src/a.py", Position(1, 5), Position(1, 8), "count")
    warning = RefactoringWarning(
        "trivia-moved", "moved", Location("src/a.py", Position(1, 1), Position(1, 2))
    )
    result = Success("/work", (edit,), (warning,))
    verify_inline(as_json_text(to_json(result)))


def test_refusal_serializes_with_optional_fields_only_when_present():
    """
    [
      {
        "status": "refused",
        "workspaceRoot": "/work",
        "reasons": [
          {
            "code": "no-symbol",
            "message": "Nothing here."
          }
        ]
      },
      {
        "status": "refused",
        "workspaceRoot": "/w",
        "reasons": [
          {
            "code": "x",
            "message": "m",
            "location": {
              "file": "a.py",
              "start": {
                "line": 1,
                "column": 1
              },
              "end": {
                "line": 1,
                "column": 1
              }
            },
            "suggestion": "do this"
          }
        ]
      }
    ]
    """
    minimal = Refused("/work", (Reason("no-symbol", "Nothing here."),))
    full = Refused(
        "/w",
        (
            Reason(
                "x", "m", Location("a.py", Position(1, 1), Position(1, 1)), "do this"
            ),
        ),
    )
    verify_inline(as_json_text([to_json(minimal), to_json(full)]))


def test_request_serializes_to_the_protocol_shape():
    """
    {
      "refactoring": "rename",
      "workspace": "/ws",
      "location": {
        "file": "a.py",
        "start": {
          "line": 2,
          "column": 3
        },
        "end": {
          "line": 2,
          "column": 3
        }
      },
      "options": {
        "newName": "count"
      }
    }
    """
    request = RenameRequest("a.py", Position(2, 3), "count")
    verify_inline(as_json_text(request.to_json("/ws")))


def test_returning_refusals_converts_the_exception_to_a_refused_result():
    @returning_refusals
    def refactoring(request, workspace):
        raise RefusalError("no-symbol", "Nothing here.", suggestion="Move the cursor.")

    workspace = Workspace.from_texts("/ws", {})
    result = refactoring(None, workspace)
    assert isinstance(result, Refused)
    assert result.reasons[0].code == "no-symbol"
    assert result.reasons[0].suggestion == "Move the cursor."


def test_unified_diff_shows_changed_files_only():
    """
    --- a/a.py
    +++ b/a.py
    @@ -1,2 +1,2 @@
     x = 1
    -y = 2
    +y = 3
    """
    verify_inline(
        unified_diff(
            {"a.py": "x = 1\ny = 2\n", "b.py": "same\n"},
            {"a.py": "x = 1\ny = 3\n", "b.py": "same\n"},
        )
    )


def test_unified_diff_marks_a_missing_final_newline():
    """
    --- a/a.py
    +++ b/a.py
    @@ -1 +1 @@
    -x = 1
    \\ No newline at end of file
    +x = 2
    \\ No newline at end of file
    """
    verify_inline(unified_diff({"a.py": "x = 1"}, {"a.py": "x = 2"}))
