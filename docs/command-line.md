# Command line

Install it with `npm install -g riktig-py`; see [Install](../README.md#install) for how it finds a Python.
To run it from a clone instead, run `./build-and-test` once, then use `.venv/bin/riktig-py` (`.venv/Scripts/riktig-py` on Windows) or `python -P -m riktigrefactor` in place of `riktig-py`.
Without `-P`, Python looks for modules in the current directory first, so a file of the workspace named like a module of the standard library, such as `types.py`, would run in place of that module.
`-P` needs Python 3.11 or later; with an earlier one, use the `riktig-py` of the clone.

Every refactoring needs a [version of Python](#the-python-version) to check against; the examples below leave out `--python`, as in a project that names one.

There is a command for each refactoring, plus `explain-refusal`, `mcp` (the [MCP server](mcp.md)), `skill`, `install`, `report-issue`, and `doctor`; `riktig-py --help` lists them, and each refactoring's page shows an example.

```shell
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count
riktig-py extract-iife --workspace . --file src/order.py --range 12:5-14:20
```

The workspace is a project root directory (the default is the current directory): every `*.py` and `*.pyw` file under it, except the [files that are not read](limitations.md#files-that-are-not-read).
A directory that is [only a part of a project](limitations.md#a-part-of-a-project) is an error that names the directory to open.
Module names come from the paths: a `src` directory at the root is an import root, like the root itself, unless it is a package.
It is a package when a file imports `src` or from it, or has a relative import that needs it to be one, or when it has an `__init__.py` and nothing imports its modules without naming `src`.
When some files use it as a package and others as an import root, every refactoring is refused (`ambiguous-module-name`).

Positions are 1-based, and columns count Unicode scalar values.
Lines end where Python ends them: at `\r\n`, `\n`, or a `\r` alone.
Instead of `--at` or `--range`, the file can hold the [selection markers](building-and-testing.md#test-cases); then `--file` may be left out when exactly one file has markers.
The markers are removed from the file when the changes are previewed or applied.

- By default the command previews the changes as a unified diff.
- `--apply` writes the changes to disk.
- `--json` prints the result using the shared protocol, without the diff.
- `--commit-message` also prints the generated commit message, in [Arlo's Commit Notation](https://github.com/RefactoringCombos/ArlosCommitNotation) with the prefix `. r` (or `! r` when the change relies on an `--allow-...` option, or has a warning that something may break; the message then names them instead of saying "Behavior-preserving"; the warning `visible-outside-workspace` alone keeps `. r`, and the message names it after "Behavior-preserving ..."; [a change of comments](change-comment.md#commit-message) has `c` instead of `r`), a `Refactor:` trailer, and a `Refactor-Tool:` trailer (see the specification's [commits](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/commit-message-generation.md)).
  With `--json`, the result has it as `commit`: `subject`, `body`, and `trailer`.
  Names in the subject are qualified by the classes and functions that hold them, such as `Order.total.count`, not by the module.
  The prefix cannot be turned off yet.
- `--commit` implies `--apply`, then commits with that message, staging and committing only the files the refactoring edited.
  Before it changes anything, it refuses with `not-a-git-repository`, or `uncommitted-changes` when a file it would edit has staged or unstaged changes, or is not tracked.
  It also refuses with `uncommitted-changes` when another file that it reads, such as a Python file or `pyproject.toml`, has uncommitted changes, is not tracked, or is deleted: it checked the change with the files on disk, but the commit has the last committed ones.
  Files that git ignores, and files that it does not read, such as most text files, may have any state.
  It never amends, pushes, or skips hooks.
  When the commit fails, for example because a hook rejects it, the changes stay applied: the result is a success with the warning `commit-failed`, which holds git's output, and the exit code is 3, which nothing else uses.

The exit code is 0 on success, 1 when the refactoring is refused, and 2 on an error such as an unknown file, a file that does not parse, a file that cannot be written, or a failure of the tool itself.
It is 3 only when `--commit` applied the changes but git made no commit.
A mistake in the request, such as a file that is not in the workspace, a position outside its file, or an option that the refactoring does not take, has no refusal code: the command says on stderr what to correct, also with `--json`.
With `--json`, an error that has a [refusal code](../refusal-codes.md), such as `file-not-parseable` or `ambiguous-module-name`, is printed as a refused result with that code, and the exit code is still 2.
`--apply` writes all the files or none: it checks every file before it writes any, and if a write fails, it puts back what it wrote and removes what it created.
It writes nothing when a file cannot be written or has changed since it was read, when a file to create exists already, or when a link leads from the workspace to a file outside it.
Each refusal has a code, listed in [refusal codes](../refusal-codes.md); see also [refusals and limitations](limitations.md).

## The Python version

riktig-py checks a change against one version of Python: it parses, compiles, and analyzes the code as that version does.
If a project targets several, it does not ensure that a change is valid on all of them.
Only the major and minor version count, so `3.8.5` means `3.8`.

What names the version, in this order:

1. The option `--python 3.8`; in a protocol request and in the MCP tools, `"python": "3.8"` in `options`.
   It is a string, since the number 3.10 is 3.1.
1. The setting `python = "3.8"`, in the table `[tool.riktig]` of `pyproject.toml`, or alone in a file `riktig.toml`.
1. The project, if it allows exactly one minor version, such as `==3.8`, `==3.8.*`, `==3.8.5`, `~=3.8.0`, or `>=3.8,<3.9`: `requires-python` in `[project]` or `python` in `[tool.poetry.dependencies]` of `pyproject.toml`, or `python_requires` (also written `python-requires`) in `setup.cfg`, or in the one call of the `setup` of setuptools or distutils in `setup.py`, which is read and never run.

Otherwise the refactoring is refused (`python-version-needed`), before the code is read; the message says what the project declares, and the suggestion has the option to add and the setting that saves it.
So it is for a range, for a value that cannot be read, such as one that `setup.py` computes or may set in another way, as `setup(**settings)` does, and when two of these files disagree.

- A workspace with several projects needs one version for all of them.
  Each project takes the nearest setting, its own or that of a directory around it, or else the nearest declaration.
  Those in hidden directories, virtual environments, `node_modules`, `build`, and `dist` do not count.
  If they differ, or one has none, give `--python`, or save a setting in the workspace root, which serves every project without its own.
- A workspace inside a git repository also takes what the directories above it say, up to the root of the repository.
- `--commit` needs a new setting to be committed first, as it does for every file that it reads.

riktig-py then runs itself with that version, if it is not the one that it started with.
It takes the first of that version from:

1. `RIKTIG_PYTHON`, the path of a Python.
   It says where a Python is, and not which version to check against: one of another version only starts the tool.
1. The active virtual environment (`VIRTUAL_ENV`).
1. `py -3.8`, on Windows.
1. `python3.8`, `python3`, and `python` on `PATH`.
1. The versions that uv has installed, when `uv` is on `PATH`.

It downloads nothing, and does not run a Python that it finds inside the workspace, such as an inactive `.venv`.
When there is none, it refuses (`python-not-available`); install it, such as with `uv python install 3.8`, or set `RIKTIG_PYTHON`.
Python 3.5 and 3.6 need the npm package; the PyPI package runs on Python 3.7 and later.

With `uvx --from riktigrefactor riktig-py`, the option `--python` before the name of the command is that of uvx: write it after the refactoring.
`doctor`, `explain-refusal`, `skill`, `install`, `report-issue`, `mcp`, and `--help` need no version.

## Experimental refactorings

Every refactoring is experimental except Rename, Extract Non-capturing Lambda / IIFE, Move Static Member, and Extract Method; `riktig-py --help` marks the others `[experimental]`.
An experimental refactoring does not yet meet the specification's [Experimental refactorings](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/correctness-and-refusal-principles.md#experimental-refactorings), so it might change behavior in cases that nobody has found yet.

`--experimental` runs it; without the option, the command refuses with the code `experimental-refactoring`, before it reads the workspace.
In a protocol request, the option is `"experimental": true` in `options`.
The option changes nothing for the other refactorings.

## Checking the location

`--selection-pattern` takes a regular expression for the code you mean to change, and the command refuses if the location holds something else, as the specification's [Checking the location](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/request-and-result-protocol.md#checking-the-location) describes.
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
A greedy `.*` before the group skips to the last place the rest can match and counts as one match, so the other places are not reported; prefer `.*?` or specific context.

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
The locations in `keep` and `additionalOccurrences` can be given this way too.

## Several locations

Some refactorings take further locations, as the specification's [Several locations](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/request-and-result-protocol.md#several-locations) describes:

- `keep` of [Replace Duplicate Function](replace-duplicate-function.md), the function to keep: `--keep-at LINE:COLUMN`, `--keep-file FILE` (by default `--file`), and `--keep-selection-pattern REGEX`, which checks `--keep-at`, or gives the location without it.
- `additionalOccurrences` of [Extract Constant](extract-constant.md) and [Extract Variable](extract-variable.md): `--also LINE:COLUMN-LINE:COLUMN` and `--also-selection-pattern REGEX`, which may both be repeated.
  `--all` (`allOccurrences`: true) finds all of them instead, and replaces every one or refuses; it cannot be combined with `--also`.
  [Extract Non-capturing Lambda / IIFE](extract-iife.md#all-occurrences) takes `--all` too, with `--new-name`.

In a request, each is an option whose value is a location, or a list of them; `file` may be left out, and is then the file of `location`:

```json
{"refactoring": "extract-constant", "location": {"file": "src/order.py", "selectionPattern": "price \\* (0\\.2)"}, "options": {"newName": "TAX_RATE", "additionalOccurrences": [{"selectionPattern": "shipping \\* (0\\.2)"}]}}
```

In a file with selection markers, a label before the marker gives one: `# keep: |area` or `# additionalOccurrences: [0.2]`.

## AI agents

`riktig-py skill` prints instructions for AI agents ([SKILL.md](../src/riktigrefactor/SKILL.md)).
`riktig-py install` prints instructions for an AI agent to install a `riktig-py` skill that runs `riktig-py skill`.

## Explaining a refusal

`riktig-py explain-refusal CODE` prints what a refusal or warning code means and what to do next, and `--json` gives it as JSON (`code`, `meaning`, `nextSteps`, and for some codes `example`).
An unknown code is a usage error that lists the codes.
The texts are in `src/riktigrefactor/explanations.py`, which [refusal-codes.md](../refusal-codes.md) matches.

## Reporting an issue

`riktig-py report-issue` prints a draft issue to stdout, with the version, operating system, and Python filled in.
It sends nothing; file it with `gh issue create --repo RiktigRefactor/RiktigRefactor.Python --title ... --body-file ...` or at <https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/new/choose>.
When riktig-py crashes, it ends its error output with how to run this command.

## Doctor

`riktig-py doctor [--workspace DIR] [--python VERSION] [--json]` reports whether riktig-py can refactor in a workspace, and changes nothing.
It reports the tool, operating system, and Python; whether npm has a newer version (it waits for the registry, and reports an error instead of staying silent; it is skipped when `CI`, `NO_UPDATE_NOTIFIER`, or `RIKTIG_NO_UPDATE_CHECK` is set, or for a build from source); whether the workspace loads, and with which Python, or the refusal code a refactoring would get; the [version of Python](#the-python-version) to check against and what names it, or the refusal; each refactoring, with `[experimental]` marked; whether `git` is on the path and the workspace is in a repository, which `--commit` needs; and, under Claude Code (`CLAUDECODE=1`), whether `.claude/skills/riktig-py/SKILL.md` is in the current directory or a parent up to the git root, or in `CLAUDE_CONFIG_DIR` or `~/.claude`.
Without `--workspace` it skips the workspace and git checks.
It exits with 1 when the workspace does not load, and with 0 otherwise.
See the specification's [Doctor](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/library-cli-mcp-and-editor-interfaces.md#doctor).
