"""The tools of the MCP server: their definitions, and what each call does.

A thin wrapper over the library, as the command line is: the requests are read as batch mode reads them, and the library
refuses an experimental refactoring without the option (see the specification's
library-cli-mcp-and-editor-interfaces.md, "MCP").
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from riktigrefactor import batch_switch, other_python, report_issue
from riktigrefactor.batch import (
    BatchAction,
    BatchRequestError,
    BatchStatus,
    action_from_json,
    python_of_the_batch,
    run_batch,
)
from riktigrefactor.commit_message import commit_message
from riktigrefactor.explanations import UnknownCodeError, explain
from riktigrefactor.protocol import (
    ALLOW_CALLER_INFO_CHANGES_OPTION,
    EXPERIMENTAL_OPTION,
    PYTHON_OPTION,
    RefusalError,
    Refused,
    RequestMistakeError,
    Result,
    Success,
    TextEdit,
)
from riktigrefactor.python_version import RUNNING_VERSION, choose_version
from riktigrefactor.refactoring_descriptor import OverRange, RefactoringDescriptor
from riktigrefactor.refactorings import REFACTORINGS, REFACTORINGS_BY_NAME
from riktigrefactor.tool_descriptions import (
    LOCATION,
    LOCATIONS,
    OPTIONS,
    SELECTION_PATTERN,
    TOOL_DESCRIPTIONS,
)
from riktigrefactor.version import VERSION
from riktigrefactor.workspace import Workspace

_EXPERIMENTAL_PREFIX = "Experimental, needs options.experimental: true."


class UnknownToolError(Exception):
    pass


class _CallError(Exception):
    """A call that gets no structured result, such as arguments that do not fit the schema; its text says what to correct."""


def tool_name(refactoring: str) -> str:
    return refactoring.replace("-", "_")


def _object(
    properties: Mapping[str, object],
    required: Sequence[str] = (),
    description: str | None = None,
) -> dict[str, Any]:
    schema = {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }
    if description is not None:
        schema["description"] = description
    return schema


def _position(description: str) -> dict[str, Any]:
    return _object(
        {
            "line": {"type": "integer", "minimum": 1, "description": "1-based line."},
            "column": {
                "type": "integer",
                "minimum": 1,
                "description": "1-based column, counting characters.",
            },
        },
        ("line", "column"),
        description,
    )


def _location(
    description: str, required: Sequence[str] = ("file", "selectionPattern")
) -> dict[str, Any]:
    return _object(
        {
            "file": {
                "type": "string",
                "description": "The file, relative to the workspace root (as results give it), or absolute.",
            },
            "selectionPattern": {"type": "string", "description": SELECTION_PATTERN},
            "start": _position("Where the target starts; may be left out, with `end`."),
            "end": _position(
                "Just after the last character of a range; may be left out."
            ),
        },
        required,
        description,
    )


def _option_schema(name: str) -> dict[str, Any]:
    schema = OPTIONS[name]
    if schema == LOCATION:
        return _location("The function to keep.", ("selectionPattern",))
    if schema == LOCATIONS:
        return {
            "type": "array",
            "items": _location("One more occurrence.", ("selectionPattern",)),
            "description": "More occurrences to replace; `file` may be left out.",
        }
    assert isinstance(schema, dict)
    return schema


def _options_schema(refactoring: str) -> dict[str, Any]:
    described = TOOL_DESCRIPTIONS[refactoring]
    properties = {name: _option_schema(name) for name in described.options}
    if refactoring != "rename":
        properties[ALLOW_CALLER_INFO_CHANGES_OPTION] = {
            "type": "boolean",
            "description": "Accepted as in other languages; Python has no caller information, so it changes nothing.",
        }
    properties[PYTHON_OPTION] = {
        "type": "string",
        "description": 'The version of Python to check the change against, such as "3.9". Needed unless the project '
        "names exactly one version or has a setting; the refusal `python-version-needed` says which to give.",
    }
    properties[EXPERIMENTAL_OPTION] = {
        "type": "boolean",
        "description": "Run an experimental refactoring, which might change behavior in cases that nobody has found "
        "yet. Tell the user, and review the result.",
    }
    return _object(properties, described.required)


_WORKSPACE = {
    "type": "string",
    "description": "The absolute path of the project's root directory.",
}


def _apply(what: str) -> dict[str, Any]:
    return {
        "type": "boolean",
        "description": f"Write the changes of {what} to disk. By default nothing is written, and the result has the "
        "edits that would be made.",
    }


def _summary_of(refactoring: str) -> str:
    described = TOOL_DESCRIPTIONS[refactoring]
    return described.does


def _description_of(refactoring: RefactoringDescriptor) -> str:
    described = TOOL_DESCRIPTIONS[refactoring.name]
    codes = ", ".join(f"`{code}`" for code in described.refusals)
    text = (
        f"{described.does}\nUse it when: {described.use}\nLocation: {described.location}\n"
        f"Needs: {described.needs}\nCommon refusals: {codes} (see `explain_refusal`).\n"
        "It preserves behavior or refuses; prefer it to editing by hand."
    )
    if refactoring.is_experimental:
        return f"{_EXPERIMENTAL_PREFIX} {text}"
    return text


def _refactoring_tool(refactoring: RefactoringDescriptor) -> dict[str, Any]:
    described = TOOL_DESCRIPTIONS[refactoring.name]
    required = ["workspace", "location"]
    if described.required:
        required.append("options")
    return {
        "name": tool_name(refactoring.name),
        "description": _description_of(refactoring),
        "inputSchema": _object(
            {
                "workspace": _WORKSPACE,
                "location": _location(described.location),
                "options": _options_schema(refactoring.name),
                "apply": _apply("the refactoring"),
            },
            required,
        ),
    }


def _batch_tool() -> dict[str, Any]:
    options = {}
    for refactoring in REFACTORINGS:
        options.update(_options_schema(refactoring.name)["properties"])
    action = _object(
        {
            "refactoring": {
                "type": "string",
                "enum": [refactoring.name for refactoring in REFACTORINGS],
                "description": "The name, with `-`, such as extract-method.",
            },
            "location": _location("Where, in the files before the batch."),
            "options": _object(
                options,
                (),
                "The options of that refactoring, as its own tool takes them.",
            ),
        },
        ("refactoring", "location"),
    )
    return {
        "name": "batch",
        "description": "Runs several refactorings together. Use it when their locations come from the same version of "
        "the files: every location refers to the files before the batch. Each action is what the tool of its "
        "refactoring takes. Nothing is applied if any action is refused, unless `bestEffort`. Common refusals: "
        "`batch-edits-overlap`, `batch-semantic-conflict`, and those of each refactoring.",
        "inputSchema": _object(
            {
                "workspace": _WORKSPACE,
                "actions": {"type": "array", "items": action},
                "bestEffort": {
                    "type": "boolean",
                    "description": "Apply the actions that succeed without conflict, instead of all or none.",
                },
                "apply": _apply("the batch"),
            },
            ("workspace", "actions"),
        ),
    }


def tool_definitions() -> list[dict[str, Any]]:
    return [
        *(_refactoring_tool(refactoring) for refactoring in REFACTORINGS),
        *([_batch_tool()] if batch_switch.BATCH_IS_ON else []),
        {
            "name": "explain_refusal",
            "description": "Says what a refusal or warning code means, and what to do next. Use it when a suggestion "
            "of a refusal is not enough.",
            "inputSchema": _object(
                {"code": {"type": "string", "description": "The code of a result."}},
                ("code",),
            ),
        },
        {
            "name": "list_refactorings",
            "description": "The refactorings of this tool, what each does, the kind of location each takes, and which "
            "are experimental.",
            "inputSchema": _object({}),
        },
    ]


_TYPES = {
    "object": (dict, "an object"),
    "array": (list, "an array"),
    "string": (str, "a string"),
    "boolean": (bool, "true or false"),
    "integer": (int, "an integer"),
}


def _check(value: Any, schema: dict[str, Any], path: str) -> None:
    """Raises `_CallError` unless the value fits the schema, of the few kinds that the definitions use."""
    python_type, name = _TYPES[schema["type"]]
    if not isinstance(value, python_type) or (
        python_type is int and isinstance(value, bool)
    ):
        raise _CallError(f"{path} must be {name}.")
    if "enum" in schema and value not in schema["enum"]:
        raise _CallError(f"{path} must be one of: {', '.join(schema['enum'])}.")
    if "minimum" in schema and value < schema["minimum"]:
        raise _CallError(f"{path} must be at least {schema['minimum']}.")
    if isinstance(value, list):
        for index, item in enumerate(value):
            _check(item, schema["items"], f"{path}[{index}]")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        others = schema["additionalProperties"]
        for key in schema.get("required", ()):
            if key not in value:
                raise _CallError(f"{path}.{key} is required.")
        for key, item in value.items():
            expected = properties.get(key, others)
            if expected is False:
                raise _CallError(
                    f"{path}.{key} is not an argument; {path} takes: {', '.join(properties) or 'nothing'}."
                )
            _check(item, expected, f"{path}.{key}")


def _existing_workspace(path: str) -> str:
    if not Path(path).is_dir():
        raise _CallError(
            f"The workspace directory {path} does not exist. Give the absolute path of the project's root directory."
        )
    return path


def _with_workspace_paths(
    location: dict[str, Any], workspace: Workspace
) -> dict[str, Any]:
    """An absolute path in the workspace, written relative to its root, as the command line does."""
    if "file" not in location:
        return location
    return {**location, "file": workspace.relative_path(location["file"])}


def _action(
    number: int,
    refactoring: str,
    location: dict[str, Any],
    options: dict[str, Any],
    workspace: Workspace,
) -> BatchAction:
    options = dict(options)
    if "keep" in options:
        options["keep"] = _with_workspace_paths(options["keep"], workspace)
    if "additionalOccurrences" in options:
        options["additionalOccurrences"] = [
            _with_workspace_paths(one, workspace)
            for one in options["additionalOccurrences"]
        ]
    request = {
        "refactoring": refactoring,
        "location": _with_workspace_paths(location, workspace),
        "options": options,
    }
    try:
        return action_from_json(number, request, workspace)
    except BatchRequestError as error:
        raise _CallError(str(error).split(": ", 1)[1]) from error


def _write(workspace: Workspace, edits: Sequence[TextEdit]) -> None:
    try:
        workspace.write_texts(workspace.apply_edits(edits))
    except OSError as error:
        notes = getattr(error, "__notes__", None)
        outcome = " ".join(notes) if notes else "No file was changed."
        raise _CallError(f"Cannot apply the changes: {error}. {outcome}") from error


def _is_refused_as_experimental(
    refactoring: RefactoringDescriptor, options: dict[str, Any]
) -> bool:
    return refactoring.is_experimental and not options.get(EXPERIMENTAL_OPTION)


def _run_refactoring(
    refactoring: RefactoringDescriptor, arguments: dict[str, Any]
) -> Result:
    path = arguments["workspace"]
    options = arguments.get("options", {})
    if _is_refused_as_experimental(refactoring, options):
        # The library refuses this too; here it comes before the workspace is looked for.
        reason = refactoring.experimental_refusal_reason()
        return Refused(str(Path(path).resolve()), (reason,))
    workspace = Workspace.load(_existing_workspace(path))
    action = _action(1, refactoring.name, arguments["location"], options, workspace)
    if action.refusal is not None:
        return Refused(workspace.root_text, (action.refusal,))
    result = refactoring.run(action.request, workspace)
    if not isinstance(result, Success):
        return result
    message = commit_message(
        refactoring.name, action.request, workspace, result, action.options
    )
    if arguments.get("apply"):
        _write(workspace, result.edits)
    return replace(result, commit=message)


def _refactoring_result(
    refactoring: RefactoringDescriptor, arguments: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    try:
        result = _run_refactoring(refactoring, arguments)
    except RefusalError as error:
        root = str(Path(arguments["workspace"]).resolve())
        result = Refused(root, (error.to_reason(),))
    return result.to_json(), isinstance(result, Refused)


def _batch_result(arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    path = _existing_workspace(arguments["workspace"])
    try:
        workspace = Workspace.load(path)
        actions = []
        for number, given in enumerate(arguments["actions"], start=1):
            name = given["refactoring"]
            options = given.get("options", {})
            _check(options, _options_schema(name), f"actions[{number - 1}].options")
            actions.append(_action(number, name, given["location"], options, workspace))
        result = run_batch(
            actions, workspace, best_effort=arguments.get("bestEffort", False)
        )
    except RefusalError as error:
        refused = Refused(str(Path(path).resolve()), (error.to_reason(),))
        return refused.to_json(), True
    if arguments.get("apply") and result.edits:
        _write(workspace, result.edits)
    return result.to_json(), result.status == BatchStatus.REFUSED


def _list_refactorings() -> dict[str, Any]:
    return {
        "refactorings": [
            {
                "name": tool_name(refactoring.name),
                "summary": _summary_of(refactoring.name),
                "location": "range"
                if isinstance(refactoring.location_kind, OverRange)
                else "cursor",
                "experimental": refactoring.is_experimental,
            }
            for refactoring in REFACTORINGS
        ]
    }


def _python_of_the_call(
    name: str, arguments: dict[str, Any]
) -> tuple[str | None, bool]:
    """The option `python` of a call, and whether the call needs a version at all."""
    if name in ("explain_refusal", "list_refactorings"):
        return None, False
    if name == "batch":
        try:
            return python_of_the_batch(arguments["actions"]), True
        except BatchRequestError as error:
            raise _CallError(str(error)) from error
    options = arguments.get("options", {})
    refactoring = REFACTORINGS_BY_NAME[name.replace("_", "-")]
    return options.get(PYTHON_OPTION), not _is_refused_as_experimental(
        refactoring, options
    )


def _other_python_for(
    name: str, arguments: dict[str, Any]
) -> other_python.OtherPython | None:
    """The Python that must answer the call, or None for the running one; raises `RefusalError`."""
    option, needs_a_version = _python_of_the_call(name, arguments)
    if not needs_a_version:
        return None
    chosen = choose_version(_existing_workspace(arguments["workspace"]), option)
    if chosen.version == RUNNING_VERSION:
        return None
    return other_python.find_python(chosen)


def _structured_result(
    name: str, arguments: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    if name == "explain_refusal":
        try:
            return explain(arguments["code"]), False
        except UnknownCodeError as error:
            raise _CallError(str(error)) from error
    if name == "list_refactorings":
        return _list_refactorings(), False
    if name == "batch":
        return _batch_result(arguments)
    refactoring = REFACTORINGS_BY_NAME[name.replace("_", "-")]
    return _refactoring_result(refactoring, arguments)


def _text_result(text: str, is_error: bool) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _structured_content_result(
    structured: dict[str, Any], is_error: bool
) -> dict[str, Any]:
    result = _text_result(json.dumps(structured, ensure_ascii=False), is_error)
    result["structuredContent"] = structured
    return result


def call_tool(
    name: str, arguments: dict[str, Any], *, is_the_chosen_python: bool = False
) -> dict[str, Any]:
    """The `tools/call` result; raises `UnknownToolError`."""
    if name == "batch" and not batch_switch.BATCH_IS_ON:
        return _text_result(batch_switch.BATCH_IS_OFF_MESSAGE, True)
    schemas = {tool["name"]: tool["inputSchema"] for tool in tool_definitions()}
    if name not in schemas:
        raise UnknownToolError(f"Unknown tool: {name}")
    try:
        _check(arguments, schemas[name], "arguments")
        if not is_the_chosen_python:
            try:
                other = _other_python_for(name, arguments)
            except RefusalError as error:
                root = str(Path(arguments["workspace"]).resolve())
                refused = Refused(root, (error.to_reason(),))
                return _structured_content_result(refused.to_json(), True)
            if other is not None:
                return other.answer_mcp_call(name, arguments)
        structured, is_error = _structured_result(name, arguments)
    except (_CallError, RequestMistakeError) as error:
        return _text_result(str(error), True)
    except RecursionError:
        return _text_result(
            "The code is nested too deeply for riktig-py to analyze.", True
        )
    except Exception as error:
        return _text_result(
            f"riktig-py failed unexpectedly: {type(error).__name__}: {error}\n"
            f"{report_issue.crash_line(VERSION)}",
            True,
        )
    return _structured_content_result(structured, is_error)
