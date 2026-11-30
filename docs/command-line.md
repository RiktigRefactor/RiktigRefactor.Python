# Command line

The package is not published yet; from a clone, run `./build-and-test` once, then use `.venv/bin/riktig-py` (`.venv/Scripts/riktig-py` on Windows) or `python -m riktigrefactor` in place of `riktig-py`.

There is a command for each refactoring, plus `batch` and `skill`; `riktig-py --help` lists them, and each refactoring's page shows an example.

```shell
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count
riktig-py extract-iife --workspace . --file src/order.py --range 12:5-14:20
riktig-py batch --workspace . actions.jsonl [--best-effort]
```

The workspace is a project root directory (the default is the current directory): every `*.py` file under it, except in virtual environments and in hidden, `__pycache__`, `build`, and `dist` directories.
Module names come from the paths: a `src` directory at the root is an import root, like the root itself.

Positions are 1-based, and columns count Unicode scalar values.
Instead of `--at` or `--range`, the file can hold the [selection markers](building-and-testing.md#test-cases); then `--file` may be left out when exactly one file has markers.
The markers are removed from the file when the changes are previewed or applied.

- By default the command previews the changes as a unified diff.
- `--apply` writes the changes to disk.
- `--json` prints the result using the shared protocol, without the diff.

The exit code is 0 on success, 1 when the refactoring is refused, and 2 on an error such as an unknown file or a file that does not parse.
Each refusal has a code, listed in [refusal codes](../refusal-codes.md); see also [refusals and limitations](limitations.md).

## Checking the location

`--selection-pattern` takes a regular expression for the code you mean to change, and the command refuses if the location holds something else, as the specification's [Checking the location](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/protocol.md#checking-the-location) describes.
In a protocol request it is `selectionPattern`, inside `location`.

```shell
riktig-py rename --file src/order.py --at 12:5 --selection-pattern '(count) = 0' --new-name total
```

The regular expression is Python `re`, with the flags `re.DOTALL` and `re.MULTILINE`.
`.` also matches line breaks (matched as `\n`), and `^` and `$` match at the start and end of each line; `\A` and `\Z` match at the start and end of the file.
With a capturing group, one match is tried from each starting point, so a group after a greedy `.*` finds only the last place it can; prefer `.*?` or specific context.

## Locating by pattern

A location may leave out `start` and `end` and give only `selectionPattern`; then the tool finds the location itself.
The pattern needs exactly one capturing group, and it must match exactly once in the file, counting the matches that `re.finditer` finds (they do not overlap) in which the group takes part.
For a refactoring that takes a cursor, the cursor is at the start of the group; for one that takes a range, the range is the whole group.
The location found is then checked as above, so for a cursor the group must be the whole identifier.

On the command line, give `--file` and `--selection-pattern` without `--at` or `--range`:

```shell
riktig-py rename --file src/order.py --selection-pattern 'def total\((count)\)' --new-name amount
```

Selection markers in the file still come first: the pattern then only checks the marked location.
In a protocol request, leave out `start` and `end`:

```json
{"refactoring": "rename", "location": {"file": "src/order.py", "selectionPattern": "def total\\((count)\\)"}, "options": {"newName": "amount"}}
```

If the pattern matches nowhere, the refactoring is refused with `pattern-not-found`, and if it matches more than once, with `pattern-ambiguous`, which lists the places.
In a batch, such a location is found in the files as they are before the batch, like every other location.
Only the request's own location can be given this way so far; the locations in `additionalOccurrences` still need `start` and `end`.

## AI agents

`riktig-py skill` prints instructions for AI agents ([SKILL.md](../src/riktigrefactor/SKILL.md)).

## Batch

`batch` runs several refactorings together, following the specification's [batch mode](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/protocol.md#batch-mode).
The file holds JSON Lines: one [protocol](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/protocol.md) request per line, such as:

```json
{"refactoring": "rename", "location": {"file": "src/order.py", "start": {"line": 12, "column": 5}, "end": {"line": 12, "column": 5}}, "options": {"newName": "count"}}
{"refactoring": "extract-iife", "location": {"file": "src/order.py", "start": {"line": 14, "column": 12}, "end": {"line": 14, "column": 30}}, "options": {}}
```

Every location refers to the files as they are before the batch, whatever the other actions change.
A location may give only `selectionPattern` ([locating by pattern](#locating-by-pattern)).
A request may leave out `workspace`; if it has one, it must be the batch's workspace.
Blank lines are skipped, and selection markers are not used.

- By default the batch is atomic (`--atomic`): if any action is refused or conflicts with another, nothing is applied.
- `--best-effort` applies the actions that succeed without conflict, and reports the rest.
- `--apply` and `--json` work as for the other commands.

When two actions conflict, the later one in the actions file is usually refused, with the code `batch-edits-overlap` or `batch-semantic-conflict`, and names the lines it conflicts with.
Renames are checked together, so a swap (`a→b` with `b→a`) or a rotation is accepted, and `a→c` with `b→c` in one scope is refused.
Every other refactoring runs again on the result of the actions before it, in file and position order, so one whose text contains a renamed name uses the new name.
Because of that order, when two of them conflict only in meaning, the later one in the source files is refused.

The JSON result has an overall `status` (`success`, `partial` when `--best-effort` applies only some actions, or `refused` when nothing is applied), the `edits` to apply, relative to the original files, and `results`: one result per action, in order.
Each result has the action's `line` in the file, its `refactoring`, and the protocol result: its own share of the edits, or its `reasons`, plus `conflictsWith` (the lines of the actions it conflicts with) for a conflict.
In an atomic batch that is refused, the actions that would succeed still show their edits, but the overall `edits` are empty.

The exit code is 0 when every action succeeds, 1 when any action is refused (even when `--best-effort` applied the others), and 2 when a line is not a request or the workspace cannot be loaded.
