# Library

```python
from riktigrefactor import Position, RenameRequest, Workspace
from riktigrefactor.rename import rename

workspace = Workspace.load("path/to/project")
result = rename(RenameRequest("src/order.py", Position(12, 5), "count"), workspace)
```

Each refactoring has a `...Request` class and a function in the module of its name, as above; the class shows the fields.
The result follows the [protocol](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/request-and-result-protocol.md): a `Success` with edits, or a `Refused` with reason codes; `riktigrefactor.protocol.to_json` gives the JSON form.
The workspace is not modified; `Workspace.apply_edits(edits)` returns the new text of each changed file.

- An [experimental refactoring](command-line.md#experimental-refactorings) also needs `experimental=True`.
- The library checks a change against the Python that runs it, so run it with the version that the project targets; only the command line and the MCP server [choose one](command-line.md#the-python-version).
- Every request takes `selection_pattern`, which [checks the location](command-line.md#checking-the-location); `riktigrefactor.selection_pattern.locate_by_pattern` [finds it from the pattern](command-line.md#locating-by-pattern).
