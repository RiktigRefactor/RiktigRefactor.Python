# Command line

Install with `npm install -g riktig-py` (see [Install](../README.md#install)).
From a clone, run `./build-and-test` once, then `.venv/bin/riktig-py` (`.venv/Scripts/riktig-py` on Windows) or `python -P -m riktigrefactor`.
Without `-P` (Python 3.11 and later), a file such as `types.py` in the current directory would replace the standard module.

```shell
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count
riktig-py extract-iife --workspace . --file src/order.py --range 12:5-14:20
```

`riktig-py --help` and `riktig-py COMMAND --help` list the commands and options.

The workspace is the project root (default: the current directory), with every `*.py` and `*.pyw` file except the [files that are not read](limitations.md#files-that-are-not-read).
Opening [only a part of a project](limitations.md#a-part-of-a-project) is an error.
Module names come from paths; a root `src` directory is also an import root unless it is a package, and mixed use of it is refused.
Lines and columns are 1-based; columns count Unicode scalar values.
Instead of `--at` or `--range`, a file can hold [selection markers](building-and-testing.md#test-cases), which are removed.

- By default the command previews a diff; `--apply` writes all files or none.
- `--json` prints the protocol result.
- `--commit-message` prints an [Arlo's Commit Notation](https://github.com/RefactoringCombos/ArlosCommitNotation) message (see [commits](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/commit-message-generation.md)): `. r`, `! r` when it relies on an `--allow-...` option or warns that something may break, or `. c` for [comments](change-comment.md).
  `visible-outside-workspace` alone keeps `. r`.
- `--commit` implies `--apply` and commits only the edited files.
  It refuses when a file that it edits or reads has uncommitted changes, so that what was checked is what is committed.
  If git fails, the changes stay, with the warning `commit-failed`.

Exit codes: 0 success, 1 refused, 2 error (bad input, unwritable file, or tool failure), 3 only when `--commit` made no commit.
`riktig-py explain-refusal CODE` explains a refusal or warning code and what to do (`--json` too).

## The Python version

riktig-py checks a change against one version of Python, major and minor.
What names it, in this order:

1. `--python 3.8`, or the string `"python": "3.8"` in `options`.
1. `python = "3.8"` in `[tool.riktig]` of `pyproject.toml`, or in `riktig.toml`.
1. A project that allows exactly one minor version (`requires-python`, poetry's `python`, or `python_requires` in `setup.cfg` or `setup.py`).

Otherwise it refuses with `python-version-needed`, and says what to do.
With several projects, each takes its nearest setting or declaration, and they must agree.
Inside a git repository, directories up to its root count.
`--commit` needs a new setting committed first.

The tool then runs itself with that version, from the first of: `RIKTIG_PYTHON`, the active virtual environment, `py -3.8` on Windows, `python3.8`, `python3` or `python` on `PATH`, and uv's Pythons.
It downloads nothing and runs no Python inside the workspace.
Python 3.5 and 3.6 need the npm package.
With `uvx`, write `--python` after the refactoring.

## Experimental refactorings

All but Rename, Extract Non-capturing Lambda / IIFE, Move Static Member, and Extract Method are [experimental](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/correctness-and-refusal-principles.md#experimental-refactorings): they might change behavior in cases nobody has found.
They need `--experimental`, or `"experimental": true` in `options`.

## Checking the location

`--selection-pattern` (`location.selectionPattern`) is a Python regular expression for the code you mean to change, with `DOTALL` and `MULTILINE`; the command refuses if the location holds something else ([specification](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/request-and-result-protocol.md#checking-the-location)).
Prefer `.*?` or specific context over a greedy `.*`.
A pattern that takes longer than 10 seconds to match, as one with a repetition in another can (`(?:.*\n)+`), is refused (`invalid-selection-pattern`).

## Locating by pattern

Without `--at` and `--range` (`start` and `end`), the pattern finds the location.
It needs exactly one capturing group and exactly one match; the cursor is the start of the group, and a range is the group.
Markers in the file come first.

```shell
riktig-py rename --file src/order.py --selection-pattern 'def total\((count)\)' --new-name amount
```

## Several locations

- `keep` of [Replace Duplicate Function](replace-duplicate-function.md): `--keep-at`, `--keep-file`, `--keep-selection-pattern`.
- `additionalOccurrences` of [Extract Constant](extract-constant.md) and [Extract Variable](extract-variable.md): `--also RANGE` and `--also-selection-pattern`, repeatable, or `--all` (`allOccurrences`), which replaces every one or refuses.
  [Extract IIFE](extract-iife.md#all-occurrences) takes `--all` too.

In a request, each is a location or a list of them ([specification](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/request-and-result-protocol.md#several-locations)).

## Other commands

- `skill` prints [instructions for AI agents](../src/riktigrefactor/SKILL.md); `install` prints how to install them as a skill.
- `mcp` runs the [MCP server](mcp.md).
- `report-issue` prints a draft issue and sends nothing.

## Doctor

`riktig-py doctor [--workspace DIR] [--python VERSION] [--json]` reports whether riktig-py can refactor in a workspace, and changes nothing: versions, updates, whether the workspace loads and with which Python, git, and the agent skill.
It exits 1 when the workspace does not load.
