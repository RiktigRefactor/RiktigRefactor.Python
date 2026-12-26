# MCP server

`riktig-py mcp` runs an [MCP](https://modelcontextprotocol.io/) server over stdin and stdout until its input ends.
The specification's [MCP section](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/library-cli-mcp-and-editor-interfaces.md#mcp) says what it does; this page says what is particular to Python.

## Protocol

- It serves protocol version 2026-07-28, where each request has its version and capabilities in `_meta`, and 2025-11-25, which starts with `initialize`.
  A client that asks `initialize` for another version gets 2025-11-25.
- It is written with the standard library only, because the [MCP SDK for Python](https://pypi.org/project/mcp/) needs Python 3.10 or later and third-party packages, and riktig-py runs on Python 3.5.

## Tools

- There is a tool for each refactoring, named with `_` for `-`, plus `explain_refusal` and `list_refactorings`.
- `workspace` is the project's root directory, and `apply: true` writes the files.
- `location` needs `file` and `selectionPattern`; `start` and `end` may be left out.
- An experimental refactoring needs `"options": {"experimental": true}`.
- Every refactoring takes `"options": {"python": "3.8"}`, the [version of Python](command-line.md#the-python-version) to check against, and needs it unless the project names one.
  The server looks it up for each call, and answers the call with that Python, so one server serves projects of different versions.
- A refused call is a result with `isError: true` and the reasons.
- `allowCallerInfoChanges` is accepted, as in the tools for other languages, and changes nothing: Python has no caller information.

## Differences from the command line

- Selection markers in files are not read.
- The older form `keepName` of `replace-duplicate-function` is not accepted; give `keep`.
