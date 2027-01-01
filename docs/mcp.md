# MCP server

`riktig-py mcp` runs an [MCP](https://modelcontextprotocol.io/) server over stdin and stdout.
This is what differs from the specification's [MCP section](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/library-cli-mcp-and-editor-interfaces.md#mcp).

- It serves protocol versions 2026-07-28 and 2025-11-25; a client that asks `initialize` for another version gets 2025-11-25.
- It uses only the standard library, because the MCP SDK needs a newer Python than riktig-py and third-party packages.
- Each refactoring is a tool, named with `_` for `-`, next to `explain_refusal` and `list_refactorings`.
- `workspace` is the project's root directory, and `apply: true` writes the files.
- `location` needs `file` and `selectionPattern`; `start` and `end` may be left out.
- An experimental refactoring needs `"options": {"experimental": true}`.
- The [version of Python](command-line.md#the-python-version) is looked up for each call, so one server serves projects of different versions.
- `allowCallerInfoChanges` is accepted and changes nothing: Python has no caller information.
- Selection markers in files are not read, and `keepName` of `replace-duplicate-function` is not accepted; give `keep`.
