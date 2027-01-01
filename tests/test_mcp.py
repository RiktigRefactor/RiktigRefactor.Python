"""`riktig-py mcp`, started as a process and spoken to in its protocol, and the descriptions of its tools."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from running_python import save_the_running_version_for

from riktigrefactor import mcp_server, mcp_tools
from riktigrefactor.explanations import EXPLANATIONS
from riktigrefactor.protocol import Location, Position
from riktigrefactor.refactorings import REFACTORINGS
from riktigrefactor.tool_descriptions import (
    LOCATION,
    LOCATIONS,
    OPTIONS,
    SELECTION_PATTERN,
    TOOL_DESCRIPTIONS,
)

REPOSITORY = Path(__file__).resolve().parents[1]

PROGRAM = textwrap.dedent("""\
    def area(width, height):
        result = width * height
        return result


    assert area(2, 3) == 6
    """)

RENAMED = PROGRAM.replace("result", "product")


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "main.py").write_bytes(PROGRAM.encode("utf-8"))
    save_the_running_version_for(root)
    return root


def modern(request_id, method, params=None, version="2026-07-28"):
    meta = {
        "io.modelcontextprotocol/protocolVersion": version,
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": dict(params or {}, _meta=meta),
    }


def call(request_id, tool, arguments):
    return modern(request_id, "tools/call", {"name": tool, "arguments": arguments})


def rename(root, **more):
    arguments = {
        "workspace": str(root),
        "location": {"file": "main.py", "selectionPattern": "(result) ="},
        "options": {"newName": "product"},
    }
    arguments.update(more)
    return arguments


def speak(*messages):
    """Starts the server, sends every message, and ends its input; a `str` is sent as it is."""
    lines = [m if isinstance(m, str) else json.dumps(m) for m in messages]
    completed = subprocess.run(
        [sys.executable, "-m", "riktigrefactor", "mcp"],
        input="".join(line + "\n" for line in lines).encode("utf-8"),
        capture_output=True,
        env=dict(os.environ, PYTHONPATH=str(Path(mcp_server.__file__).parents[1])),
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    responses = [
        json.loads(line) for line in completed.stdout.decode("utf-8").splitlines()
    ]
    assert all(response["jsonrpc"] == "2.0" for response in responses)
    return responses


def test_a_client_that_stops_reading_ends_the_server_quietly():
    with subprocess.Popen(
        [sys.executable, "-m", "riktigrefactor", "mcp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=dict(os.environ, PYTHONPATH=str(Path(mcp_server.__file__).parents[1])),
    ) as server:
        assert server.stdin is not None
        assert server.stdout is not None
        assert server.stderr is not None
        server.stdout.close()

        ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        server.stdin.write(json.dumps(ping).encode() + b"\n")
        server.stdin.close()
        errors = server.stderr.read()

    assert (server.returncode, errors) == (0, b"")


def result_of(message):
    [response] = speak(message)
    return response["result"]


def structured(root, **more):
    return result_of(call(1, "rename", rename(root, **more)))["structuredContent"]


def test_a_client_of_2025_11_25_initializes_lists_the_tools_and_calls_one(workspace):
    initialize = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    initialized = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    ping = {"jsonrpc": "2.0", "id": 2, "method": "ping"}
    listing = {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}
    calling = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {"name": "rename", "arguments": rename(workspace)},
    }

    responses = speak(initialize, initialized, ping, listing, calling)

    assert [response["id"] for response in responses] == [1, 2, 3, 4]
    assert responses[0]["result"]["protocolVersion"] == "2025-11-25"
    assert responses[0]["result"]["capabilities"] == {"tools": {}}
    assert "selectionPattern" in responses[0]["result"]["instructions"]
    assert responses[1]["result"] == {}
    assert "rename" in [tool["name"] for tool in responses[2]["result"]["tools"]]
    assert "resultType" not in responses[2]["result"]
    assert responses[3]["result"]["structuredContent"]["status"] == "success"


def test_a_client_of_2026_07_28_discovers_and_lists_without_initializing():
    discovered, listed = speak(
        modern(1, "server/discover"), modern("two", "tools/list")
    )

    assert discovered["result"]["supportedVersions"] == ["2026-07-28"]
    assert discovered["result"]["resultType"] == "complete"
    assert listed["id"] == "two"
    assert listed["result"]["resultType"] == "complete"
    assert listed["result"]["ttlMs"] == 0
    assert listed["result"]["cacheScope"] == "private"


def test_every_refactoring_and_the_other_tools_are_listed():
    listed = result_of(modern(1, "tools/list"))["tools"]

    names = [tool["name"] for tool in listed]
    assert names == [r.name.replace("-", "_") for r in REFACTORINGS] + [
        "explain_refusal",
        "list_refactorings",
    ]
    by_name = {tool["name"]: tool for tool in listed}
    assert by_name["inline_variable"]["description"].startswith(
        "Experimental, needs options.experimental: true."
    )
    assert not by_name["rename"]["description"].startswith("Experimental")
    location = by_name["rename"]["inputSchema"]["properties"]["location"]
    assert location["required"] == ["file", "selectionPattern"]
    assert location["properties"]["selectionPattern"]["description"] == (
        SELECTION_PATTERN
    )


def test_every_object_of_every_schema_forbids_other_properties():
    def check(schema):
        if schema["type"] == "object":
            assert schema["additionalProperties"] in (False, {"type": "string"})
            for one in schema.get("properties", {}).values():
                check(one)
        if schema["type"] == "array":
            check(schema["items"])

    for tool in mcp_tools.tool_definitions():
        check(tool["inputSchema"])


def test_preview_returns_the_edits_and_writes_nothing(workspace):
    result = result_of(call(1, "rename", rename(workspace)))

    assert result["isError"] is False
    assert result["structuredContent"]["status"] == "success"
    assert {e["newText"] for e in result["structuredContent"]["edits"]} == {"product"}
    assert result["structuredContent"]["commit"]["subject"]
    assert json.loads(result["content"][0]["text"]) == result["structuredContent"]
    assert (workspace / "main.py").read_bytes() == PROGRAM.encode("utf-8")
    assert {path.name for path in workspace.iterdir()} == {"main.py", "riktig.toml"}


def test_apply_writes_the_edits(workspace):
    result = structured(workspace, apply=True)

    assert result["status"] == "success"
    assert (workspace / "main.py").read_bytes() == RENAMED.encode("utf-8")


def test_the_result_is_the_same_as_that_of_the_command_line(workspace):
    over_mcp = structured(workspace)

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "riktigrefactor",
            "rename",
            "--workspace",
            str(workspace),
            "--file",
            "main.py",
            "--selection-pattern",
            "(result) =",
            "--new-name",
            "product",
            "--commit-message",
            "--json",
        ],
        stdout=subprocess.PIPE,
        env=dict(os.environ, PYTHONPATH=str(Path(mcp_server.__file__).parents[1])),
    )

    assert over_mcp == json.loads(completed.stdout.decode("utf-8"))


def test_a_refusal_is_an_error_with_its_reasons_and_writes_nothing(workspace):
    result = result_of(
        call(
            1,
            "rename",
            rename(workspace, options={"newName": "width"}, apply=True),
        )
    )

    assert result["isError"] is True
    assert result["structuredContent"]["status"] == "refused"
    [reason] = result["structuredContent"]["reasons"]
    assert reason["code"] == "binding-would-change"
    assert (workspace / "main.py").read_bytes() == PROGRAM.encode("utf-8")


def test_an_experimental_refactoring_needs_the_option(workspace):
    location = {"file": "main.py", "selectionPattern": "(result) ="}
    arguments = {"workspace": str(workspace), "location": location}

    refused, applied = speak(
        call(1, "inline_variable", arguments),
        call(
            2,
            "inline_variable",
            dict(arguments, options={"experimental": True}, apply=True),
        ),
    )

    reasons = refused["result"]["structuredContent"]["reasons"]
    assert [reason["code"] for reason in reasons] == ["experimental-refactoring"]
    assert applied["result"]["structuredContent"]["status"] == "success"
    assert b"return width * height" in (workspace / "main.py").read_bytes()


@pytest.mark.parametrize(
    ("location", "code"),
    [
        ({"selectionPattern": "(nothing)"}, "pattern-not-found"),
        ({"selectionPattern": "(result)"}, "pattern-ambiguous"),
        (
            {
                "selectionPattern": "width",
                "start": {"line": 2, "column": 5},
            },
            "selection-pattern-mismatch",
        ),
    ],
)
def test_a_wrong_location_is_refused(workspace, location, code):
    result = structured(
        workspace, location=dict({"file": "main.py"}, **location), apply=True
    )

    assert [reason["code"] for reason in result["reasons"]] == [code]


def assert_is_a_mistake(result, said):
    assert result["isError"] is True
    assert said in result["content"][0]["text"]
    assert "structuredContent" not in result


@pytest.mark.usefixtures("batch_switched_on")
@pytest.mark.parametrize("is_absolute", [False, True])
@pytest.mark.parametrize("in_a_batch", [False, True])
def test_a_file_outside_the_workspace_is_a_mistake_not_a_refusal(
    workspace, is_absolute, in_a_batch
):
    outside = workspace.parent / "outside.py"
    outside.write_bytes(PROGRAM.encode("utf-8"))
    file = str(outside) if is_absolute else "../outside.py"
    location = {"file": file, "selectionPattern": "(result) ="}
    options = {"newName": "product"}
    if in_a_batch:
        action = {"refactoring": "rename", "location": location, "options": options}
        arguments = {"workspace": str(workspace), "actions": [action], "apply": True}
        result = mcp_tools.call_tool("batch", arguments)
    else:
        result = result_of(
            call(1, "rename", rename(workspace, location=location, apply=True))
        )

    assert_is_a_mistake(result, "outside.py is not a Python file of the workspace")
    assert outside.read_bytes() == PROGRAM.encode("utf-8")


def test_a_position_outside_the_file_is_a_mistake_not_a_refusal(workspace):
    location = {
        "file": "main.py",
        "selectionPattern": "result",
        "start": {"line": 99, "column": 1},
    }

    result = result_of(call(1, "rename", rename(workspace, location=location)))

    assert_is_a_mistake(result, "99:1 is not a position in main.py")


def test_every_refactoring_but_rename_takes_allow_caller_info_changes(workspace):
    offered = {
        tool["name"]: "allowCallerInfoChanges"
        in tool["inputSchema"]["properties"]["options"]["properties"]
        for tool in mcp_tools.tool_definitions()
        if "options" in tool["inputSchema"]["properties"]
    }
    assert [name for name, is_offered in offered.items() if not is_offered] == [
        "rename"
    ]
    arguments = {
        "workspace": str(workspace),
        "location": {"file": "main.py", "selectionPattern": "(result) ="},
        "options": {"experimental": True, "allowCallerInfoChanges": True},
    }
    result = result_of(call(1, "inline_variable", arguments))
    assert result["structuredContent"]["status"] == "success"


def test_without_the_opt_in_the_workspace_is_not_looked_for():
    location = {"file": "main.py", "selectionPattern": "(result) ="}
    arguments = {"workspace": "/no/such/directory", "location": location}

    result = result_of(call(1, "inline_variable", arguments))

    [reason] = result["structuredContent"]["reasons"]
    assert reason["code"] == "experimental-refactoring"


def test_apply_does_not_write_through_a_link_out_of_the_workspace(workspace):
    outside = workspace.parent / "outside.py"
    outside.write_bytes(PROGRAM.encode("utf-8"))
    (workspace / "main.py").unlink()
    try:
        (workspace / "main.py").symlink_to(outside)
    except OSError:
        pytest.skip("this system does not let the user make links")

    result = result_of(call(1, "rename", rename(workspace, apply=True)))

    assert_is_a_mistake(result, "main.py is a link")
    assert outside.read_bytes() == PROGRAM.encode("utf-8")


def test_an_absolute_path_in_the_workspace_works(workspace):
    location = {"file": str(workspace / "main.py"), "selectionPattern": "(result) ="}

    result = structured(workspace, location=location)

    assert {edit["file"] for edit in result["edits"]} == {"main.py"}


@pytest.mark.parametrize(
    ("changes", "said"),
    [
        ({"options": {"newNmae": "product"}}, "newName is required"),
        (
            {"options": {"newName": "product", "force": True}},
            "arguments.options.force is not an argument",
        ),
        ({"aply": True}, "arguments.aply is not an argument"),
        ({"apply": "yes"}, "arguments.apply must be true or false"),
        (
            {"location": {"file": "main.py"}},
            "arguments.location.selectionPattern is required",
        ),
        ({"workspace": "/no/such/directory"}, "does not exist"),
    ],
)
def test_arguments_that_do_not_fit_are_an_error_that_says_what_to_correct(
    workspace, changes, said
):
    result = result_of(call(1, "rename", rename(workspace, **changes)))

    assert result["isError"] is True
    assert said in result["content"][0]["text"]
    assert "structuredContent" not in result


def test_malformed_messages_get_errors_and_the_server_keeps_running(workspace):
    no_capabilities = modern(3, "tools/list")
    del no_capabilities["params"]["_meta"]["io.modelcontextprotocol/clientCapabilities"]

    responses = speak(
        "this is not JSON",
        "[]",
        {"jsonrpc": "2.0", "id": 1},
        modern(2, "no/such/method"),
        no_capabilities,
        modern(4, "tools/list", version="1999-01-01"),
        call(5, "no_such_tool", {}),
        {"jsonrpc": "2.0", "id": 6, "method": "server/discover"},
        {"jsonrpc": "2.0", "method": "notifications/cancelled"},
        modern(7, "tools/list"),
    )

    assert [(r["id"], r.get("error", {}).get("code")) for r in responses] == [
        (None, -32700),
        (None, -32600),
        (1, -32600),
        (2, -32601),
        (3, -32602),
        (4, -32022),
        (5, -32602),
        (6, -32602),
        (7, None),
    ]
    assert responses[5]["error"]["data"] == {
        "supported": ["2026-07-28"],
        "requested": "1999-01-01",
    }


def test_a_workspace_that_does_not_parse_is_refused(workspace):
    (workspace / "broken.py").write_bytes(b"def (:\n")

    result = structured(workspace)

    assert [reason["code"] for reason in result["reasons"]] == ["file-not-parseable"]


def test_a_crash_is_an_error_with_the_text_of_the_command_line(monkeypatch, workspace):
    def fail(*_):
        raise KeyError("boom")

    monkeypatch.setattr(mcp_tools, "_refactoring_result", fail)

    result = mcp_tools.call_tool("rename", rename(workspace))

    assert result["isError"] is True
    assert "riktig-py report-issue" in result["content"][0]["text"]


def test_batch_is_switched_off(workspace):
    arguments = {"workspace": str(workspace), "actions": [], "apply": True}

    result = result_of(call(1, "batch", arguments))

    assert_is_a_mistake(result, "batch is switched off for now")


@pytest.mark.usefixtures("batch_switched_on")
def test_batch_applies_several_refactorings(workspace):
    actions = [
        {
            "refactoring": "rename",
            "location": {"file": "main.py", "selectionPattern": "(result) ="},
            "options": {"newName": "product"},
        },
        {
            "refactoring": "rename",
            "location": {"file": "main.py", "selectionPattern": r"def area\((width)"},
            "options": {"newName": "length"},
        },
    ]
    arguments = {"workspace": str(workspace), "actions": actions, "apply": True}

    result = mcp_tools.call_tool("batch", arguments)

    assert result["isError"] is False
    assert [one["line"] for one in result["structuredContent"]["results"]] == [1, 2]
    assert result["structuredContent"]["commit"]["subject"]
    text = (workspace / "main.py").read_bytes()
    assert b"product = length * height" in text


@pytest.mark.usefixtures("batch_switched_on")
@pytest.mark.parametrize(
    ("best_effort", "status", "is_error"),
    [(False, "refused", True), (True, "partial", False)],
)
def test_batch_with_a_refused_action(workspace, best_effort, status, is_error):
    location = {"file": "main.py", "selectionPattern": "(result) ="}
    actions = [
        {
            "refactoring": "rename",
            "location": location,
            "options": {"newName": "product"},
        },
        {"refactoring": "inline-variable", "location": location},
    ]
    arguments = {
        "workspace": str(workspace),
        "actions": actions,
        "bestEffort": best_effort,
    }

    result = mcp_tools.call_tool("batch", arguments)

    assert result["structuredContent"]["status"] == status
    assert result["isError"] is is_error
    assert (workspace / "main.py").read_bytes() == PROGRAM.encode("utf-8")


@pytest.mark.usefixtures("batch_switched_on")
def test_batch_forbids_an_option_of_another_refactoring(workspace):
    action = {
        "refactoring": "rename",
        "location": {"file": "main.py", "selectionPattern": "(result) ="},
        "options": {"newName": "product", "target": "other"},
    }

    result = mcp_tools.call_tool(
        "batch", {"workspace": str(workspace), "actions": [action]}
    )

    assert result["isError"] is True
    assert "actions[0].options.target" in result["content"][0]["text"]


def test_explain_refusal():
    known, unknown = speak(
        call(1, "explain_refusal", {"code": "binding-would-change"}),
        call(2, "explain_refusal", {"code": "no-such-code"}),
    )

    assert known["result"]["structuredContent"]["code"] == "binding-would-change"
    assert known["result"]["structuredContent"]["nextSteps"]
    assert unknown["result"]["isError"] is True
    assert "pattern-ambiguous" in unknown["result"]["content"][0]["text"]


def test_list_refactorings():
    result = result_of(call(1, "list_refactorings", {}))

    listed = result["structuredContent"]["refactorings"]
    assert [one["name"] for one in listed] == [
        r.name.replace("-", "_") for r in REFACTORINGS
    ]
    assert listed[0] == {
        "name": "rename",
        "summary": TOOL_DESCRIPTIONS["rename"].does,
        "location": "cursor",
        "experimental": False,
    }


def test_every_refactoring_is_described_with_codes_that_exist():
    assert set(TOOL_DESCRIPTIONS) == {r.name for r in REFACTORINGS}
    for described in TOOL_DESCRIPTIONS.values():
        assert set(described.refusals) <= set(EXPLANATIONS)
        assert set(described.required) <= set(described.options) <= set(OPTIONS)


_ACCEPTED_BUT_NOT_OFFERED = {"keepName"}  # an older form of `keep`


class _ReadOptions(dict):
    def __init__(self, values) -> None:
        super().__init__(values)
        self.read = set()

    def get(self, key, default=None):
        self.read.add(key)
        return super().get(key, default)

    def __getitem__(self, key) -> object:
        self.read.add(key)
        return super().__getitem__(key)

    def __contains__(self, key) -> bool:
        self.read.add(key)
        return super().__contains__(key)


def _a_value_of(name):
    schema = OPTIONS[name]
    if schema == LOCATION:
        return {"selectionPattern": "(x)"}
    if schema == LOCATIONS:
        return []
    if "enum" in schema:
        return schema["enum"][0]
    if name == "allOccurrences":
        return True  # Extract IIFE takes `newName` only with it
    return {"string": "name", "boolean": False, "array": [], "object": {}}[
        schema["type"]
    ]


@pytest.mark.parametrize("refactoring", REFACTORINGS, ids=lambda r: r.name)
def test_a_tool_offers_the_options_that_its_refactoring_reads(refactoring):
    described = TOOL_DESCRIPTIONS[refactoring.name]
    options = _ReadOptions({name: _a_value_of(name) for name in described.options})
    location = Location("main.py", Position(1, 1), Position(1, 1))

    refactoring.request_from_protocol(location, options)

    read = options.read - _ACCEPTED_BUT_NOT_OFFERED - {"experimental"}
    assert read == set(described.options)


def test_the_tool_descriptions_have_the_words_of_the_skill():
    skill = (REPOSITORY / "src" / "riktigrefactor" / "SKILL.md").read_text(
        encoding="utf-8"
    )

    assert SELECTION_PATTERN in re.sub(r"\n+", " ", skill)


def test_the_skill_recommends_only_refactorings_that_the_tool_has():
    skill = (REPOSITORY / "src" / "riktigrefactor" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    table = skill.split("| You want to | Use |")[1].split("\n\n")[0]

    recommended = set(re.findall(r"`([a-z-]+)`", table))

    assert recommended <= {r.name for r in REFACTORINGS}


def test_llms_txt_links_to_files_that_exist():
    text = (REPOSITORY / "llms.txt").read_text(encoding="utf-8")
    ours = (
        "https://raw.githubusercontent.com/RiktigRefactor/RiktigRefactor.Python/main/"
    )

    paths = [
        link[len(ours) :]
        for link in re.findall(r"\((\S+)\)", text)
        if link.startswith(ours)
    ]

    assert paths
    assert [path for path in paths if not (REPOSITORY / path).is_file()] == []
