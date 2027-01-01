"""`riktig-py mcp`: a Model Context Protocol server on stdin and stdout, written without the MCP SDK, which needs
third-party packages and a newer Python than riktig-py does.

It speaks protocol 2026-07-28, where every request carries its own version and capabilities in `_meta`, and 2025-11-25,
where the client starts with `initialize`. It keeps no state: each request says by itself which of the two it is.
"""

from __future__ import annotations

import json
import os
import sys
from typing import BinaryIO

from riktigrefactor.mcp_tools import UnknownToolError, call_tool, tool_definitions
from riktigrefactor.version import VERSION

MODERN_VERSION = "2026-07-28"
HANDSHAKE_VERSION = "2025-11-25"

_VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
_CAPABILITIES_KEY = "io.modelcontextprotocol/clientCapabilities"
_SERVER_INFO_KEY = "io.modelcontextprotocol/serverInfo"

_PARSE_ERROR = -32700
_INVALID_REQUEST = -32600
_METHOD_NOT_FOUND = -32601
_INVALID_PARAMS = -32602
_INTERNAL_ERROR = -32603
_UNSUPPORTED_PROTOCOL_VERSION = -32022

INSTRUCTIONS = """\
riktig-py refactors Python code and preserves its behavior, or refuses.

When: for every change that one of these tools covers, use the tool instead of editing by hand, also when the edit \
looks easy and the code has no tests. Refactor for a reason, in small steps, and only as far as the task needs.

Locations: give `file` and a `selectionPattern` whose one group is the target, and leave out the line and column. \
Each tool says whether it takes a cursor (the whole identifier or keyword) or a range.

Python version: a change is checked against one version of Python, not against every version that a project supports. \
Unless the project names exactly one, give it as `python` in `options`, such as "3.8", the lowest that the project \
supports; the refusal `python-version-needed` says how.

Refusals: a refusal is a fact about the code. Do what its suggestion says, often another selection or a refactoring to \
do first; `explain_refusal` says more. Ask the user before any `allow...` option. Never make the same change by hand \
without telling the user that nothing has checked it. Ask before opting in to an experimental refactoring, and review \
its result. Read the warnings.

Commits: commit each refactoring on its own, apart from behavior changes, with the message of the result's `commit`.
"""


class _ProtocolError(Exception):
    def __init__(self, code: int, message: str, data: object = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


def _server_info() -> dict[str, object]:
    return {"name": "riktig-py", "version": VERSION}


def _initialize(params: dict[str, object]) -> dict[str, object]:
    if not isinstance(params.get("protocolVersion"), str):
        raise _ProtocolError(_INVALID_PARAMS, "initialize needs a protocolVersion.")
    return {
        "protocolVersion": HANDSHAKE_VERSION,
        "capabilities": {"tools": {}},
        "serverInfo": _server_info(),
        "instructions": INSTRUCTIONS,
    }


def _check_envelope(meta: dict[str, object]) -> None:
    missing = [key for key in (_VERSION_KEY, _CAPABILITIES_KEY) if key not in meta]
    if missing:
        raise _ProtocolError(
            _INVALID_PARAMS, f"params._meta needs {' and '.join(missing)}."
        )
    version = meta[_VERSION_KEY]
    if not isinstance(version, str):
        raise _ProtocolError(_INVALID_PARAMS, f"{_VERSION_KEY} must be a string.")
    if version != MODERN_VERSION:
        raise _ProtocolError(
            _UNSUPPORTED_PROTOCOL_VERSION,
            f"Unsupported protocol version: {version}",
            {"supported": [MODERN_VERSION], "requested": version},
        )


def _tools_call(params: dict[str, object]) -> dict[str, object]:
    name = params.get("name")
    arguments = params.get("arguments", {})
    if not isinstance(name, str) or not isinstance(arguments, dict):
        raise _ProtocolError(
            _INVALID_PARAMS, "tools/call needs a name and an object of arguments."
        )
    try:
        return call_tool(name, arguments)
    except UnknownToolError as error:
        raise _ProtocolError(_INVALID_PARAMS, str(error)) from error


def _result(method: str, params: dict[str, object]) -> dict[str, object]:
    if method == "initialize":
        return _initialize(params)
    meta = params.get("_meta")
    is_modern = method == "server/discover" or (
        isinstance(meta, dict) and _VERSION_KEY in meta
    )
    if is_modern:
        _check_envelope(meta if isinstance(meta, dict) else {})
    cache_hints = {"ttlMs": 0, "cacheScope": "private"} if is_modern else {}
    if method == "server/discover":
        result = {
            "supportedVersions": [MODERN_VERSION],
            "capabilities": {"tools": {}},
            "instructions": INSTRUCTIONS,
            **cache_hints,
        }
    elif method == "tools/list":
        result = {"tools": tool_definitions(), **cache_hints}
    elif method == "tools/call":
        result = _tools_call(params)
    elif method == "ping" and not is_modern:
        result = {}
    else:
        raise _ProtocolError(_METHOD_NOT_FOUND, f"Method not found: {method}")
    if is_modern:
        result["resultType"] = "complete"
        result["_meta"] = {_SERVER_INFO_KEY: _server_info()}
    return result


def _error(
    request_id: object, code: int, message: str, data: object = None
) -> dict[str, object]:
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def response_to(message: object) -> dict[str, object] | None:
    """The response to a decoded message, or None for a notification or a response."""
    if not isinstance(message, dict):
        return _error(None, _INVALID_REQUEST, "A message is a JSON object.")
    method = message.get("method")
    if method is None and ("result" in message or "error" in message):
        return None
    request_id = message.get("id")
    has_a_usable_id = isinstance(request_id, (str, int)) and not isinstance(
        request_id, bool
    )
    if (
        message.get("jsonrpc") != "2.0"
        or not isinstance(method, str)
        or ("id" in message and not has_a_usable_id)
    ):
        return _error(
            request_id if has_a_usable_id else None,
            _INVALID_REQUEST,
            "Not a JSON-RPC 2.0 request.",
        )
    if "id" not in message:
        return None
    params = message.get("params", {})
    if not isinstance(params, dict):
        return _error(request_id, _INVALID_PARAMS, "params must be an object.")
    try:
        result = _result(method, params)
    except _ProtocolError as error:
        return _error(request_id, error.code, str(error), error.data)
    except Exception as error:
        return _error(request_id, _INTERNAL_ERROR, f"{type(error).__name__}: {error}")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve(incoming: BinaryIO, outgoing: BinaryIO) -> None:
    """Answers each line of `incoming` on `outgoing`, both binary, until the input ends."""
    for line in iter(incoming.readline, b""):
        if not line.strip():
            continue
        try:
            message = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            response: dict[str, object] | None = _error(
                None, _PARSE_ERROR, "Parse error: a line is not JSON."
            )
        else:
            response = response_to(message)
        if response is not None:
            outgoing.write(json.dumps(response).encode("ascii") + b"\n")
            outgoing.flush()


def serve_standard_streams() -> None:
    """Only protocol messages reach stdout: anything else that writes to it, a child process too, writes to stderr."""
    sys.stdout.flush()
    protocol = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    try:
        serve(sys.stdin.buffer, protocol)
        protocol.close()
    except OSError:
        # The client closed the output, which Windows does not report as a `BrokenPipeError`.
        # Python flushes the stream again when it finalizes it, which would fail again.
        os.dup2(os.open(os.devnull, os.O_WRONLY), protocol.fileno())
