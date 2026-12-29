# Building and testing

Install [Git](https://git-scm.com/) and [Mise](https://mise.jdx.dev/).
Mise provides Python and creates a virtual environment in `.venv`, so nothing else needs to be installed:

```shell
./build-and-test
```

`build-and-test` checks the types, installs the package, pytest, and ApprovalTests into the virtual environment and runs every test; `build-and-test.cmd` does the same on Windows through Git for Windows' Bash.
Without Mise, in a virtual environment: `python -m pip install -e ".[dev]"` and `python -m pytest`.

The tool needs Python 3.7 or later and has no run-time dependencies: it uses only `ast` and `symtable` from the standard library.
The npm package also runs with Python 3.5 and 3.6: [older_python.py](../npm/older_python.py) makes a copy of the code for it, without postponed annotations, f-strings and dataclasses, and with dictionaries that keep their order.
It stops with an error when the code uses something of `dataclasses` that the copy has no replacement for; other newer parts of the standard library are found only by the tests, so use [older_python_support.py](../npm/older_python_support.py) for them.
To test the copy, run `python npm/older_python.py --with-tests <directory>`, and then pytest in that directory with Python 3.5 or 3.6.
`mise run quick-check` finds in seconds, without running a test, what would otherwise cost a round of CI: it checks the types, and imports the tool and its tests with the current Python, with 3.7, and, as the copy, with 3.5, where any warning is an error.
The first time, it gets these two older versions from conda-forge, which takes about a minute, and keeps them in `~/.cache/riktigrefactor`.
CI tests every pull request and every push to `main` with all versions on Linux and Windows.
The newest one, with mypy, and the oldest ones (3.7, and the copy with 3.5) run first; the others start when these pass, and the first failure cancels what is left.
The tests in `tests/test_other_python.py` start the tool with other versions of Python that are installed, and skip those that are not; CI installs Python 3.8 for them.
Tests run the programs of the test cases with the same interpreter that runs pytest.

## Types

`mise mypy` checks the types with [mypy](https://mypy.readthedocs.io), as strictly as `mypy.ini` says; `build-and-test` runs it too.
`mypy.ini` suppresses the findings that were there when mypy was added, for each module and kind of finding.
New code gets no suppression, and one that nothing needs any more should go.

mypy assumes Python 3.15, the target.
It cannot assume a version before 3.10, so only the tests find what Python 3.7 to 3.9 do not have, and it does not check the copy for Python 3.5 and 3.6.

## Publishing

`./release` starts the publishing workflow on GitHub, which publishes what `main` on `origin` holds, not your local commits:

```shell
./release 1.2.3       # a release
./release prerelease  # a prerelease, such as npm and GitHub 0.1.0-ci.9, and on PyPI, which does not allow that form, 0.1.0a9
```

The version in `main`, in `pyproject.toml`, `version.py` and `package.json`, is the next version to release.
A prerelease is named after it.
After a release, the workflow raises it by a patch.
When the changes since the release call for a minor or major version by the [specification's rule](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/testing-releases-and-telemetry.md), raise it by hand, such as with `python3 scripts/release_version.py set 1.3.0`.
The workflow publishes only a version above the latest release, which is the highest tag `vX.Y.Z`.

Before it publishes, the workflow runs all tests, and [uses the packed tool as a user does](https://github.com/RiktigRefactor/RiktigRefactor.FuzzTesting/blob/main/docs/design.md#as-a-user): it follows the tutorial and the katas, and refactors a huge project and runs its tests, which takes about half an hour.
It needs a GitHub login: run `mise exec -- gh auth login` once.

## Code smells

`mise run habit-hooks` reports code smells with [Habit Hooks](https://github.com/habit-hooks/habit-hooks), configured in `.habit-hooks/config.toml`.
Pass options after `--`, for example `mise run habit-hooks -- --branch main` for only the files that changed since `main`.
On Windows it needs the Visual C++ runtime; without it, the `jscpd` sensor fails and the run is reported as incomplete.

## Inline approvals

Some tests compare multi-line output with [ApprovalTests](https://github.com/approvals/ApprovalTests.Python) inline approvals: the test's docstring is the approved text, and the test calls `verify_inline` from `tests/inline_approval.py`.
For a new test, start with an empty docstring (the opening and closing quotes on separate lines), run it, read the received text, and approve it only if it is correct.
A test can have only one approval, so parametrized tests keep plain asserts.
The test cases below do not use ApprovalTests; their format is the specification's.

## Test cases

Test cases live in `tests/cases/<refactoring>/<group>/<case>/`, in the [format defined by the specification](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/test-case-format.md): a `case.json`, an `input/` directory, and an `expected/` directory unless the case expects a refusal.
The program's entry point is `main.py` in `input/` and in `expected/`, and each must exit with status 0.
Printing is not an assertion: the runner does not compare what the two programs print, so each input must `assert` something about the refactored code that fails if the refactoring changes its behavior (a trace log asserted as a whole for order, direct assertions for identity and timing).
Programs run with `python -s -B main.py` in a temporary copy of the directory, so sibling modules can be imported; a case can list extra import roots, relative to the directory, in `"pythonPath"` (for example `["src"]`).

`case.json` fields: `options` (such as `{"newName": "count"}`), `refuse` (the expected refusal code), `naiveShouldFail`, `warnings`, `spec`, `notes`, `minimumPythonVersion`, and `maximumPythonVersion`.
A case whose program behaves differently, or does not parse, on an older supported Python has a `minimumPythonVersion` (such as `"3.14"`), and is skipped before that version; prefer a program that works on every supported version.
Where a later Python makes the refactoring safe or unsafe, `maximumPythonVersion` (inclusive) goes with a second case that has the next version as its minimum.

Batch cases, under `tests/cases/batch/`, have no markers: their `actions.jsonl` holds one request per line, with locations in `input/`, and `refuse` is the code of the first refused action.
Their naive implementation runs each action alone and applies the union of the edits that do not overlap.

A marker with a label gives a [further location](command-line.md#several-locations): `# keep: |area` or `# additionalOccurrences: [60]`, also after another marker on the line.

The selection is marked in the input with comments, which are removed before the refactoring runs:

```python
total = price * qty + shipping  # [price * qty]
total = x + x  # [x]#2   (the second occurrence)
print(count)  # |count  (a cursor at the start of "count")

# [
a = f(x)
b = g(a)
# ]
```

Where markers cannot mark the selection, as for a comment, `selectionPattern` in `case.json` finds it in `main.py`: a regular expression whose one group is the range.

Run the tests with `RIKTIG_WRITE_EXPECTED=1` to write `expected/` for a new case, then read it and confirm it is correct before keeping it.
Edge cases must fail under the deliberately naive implementation of the refactoring in `tests/naive.py`.

### Citing the language specification

Python's specification is the [Language Reference](https://docs.python.org/3/reference/).
Following the [specification's citation table](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/test-case-format.md#citations), every test case lists, in its `spec` field, sections of the Language Reference, written as `Python §<number> <title>` with the number and title as on the page for the latest Python version, for example `Python §4.2.2 Resolution of names`.
For a feature that has no section of its own, such as a PEP that the reference describes only in passing, write `Python feature: <name>`, for example `Python feature: PEP 695 type parameter scopes`.
The runner rejects any other form.

## Enumeration

`tests/test_enumeration.py` tries Extract Non-capturing Lambda / IIFE on every expression and every run of up to three statements of the programs in `tests/enumeration/`, and Rename on every name, and checks that each result that is not refused prints the same.
A normal run tries a sample, chosen with a fixed seed, which takes less than a minute.
Run it with `RIKTIG_ENUMERATE_ALL=1` to try everything, which takes a few minutes; do that after changing one of these refactorings.
A new program is one file, or a directory with a `main.py`; it should combine features, depend on the order of what it does, and print a lot.

`tests/test_extract_method_every_place.py` tries Extract Method on the expressions and runs of statements of the programs of the `extract-method` and `extract-iife` cases, and checks that each result that is not refused exits, prints, and raises as the program did.
It runs only with `RIKTIG_EVERY_PLACE=1`, and runs the programs of at most `RIKTIG_EVERY_PLACE_RUNS` (10 by default) results per case, which takes about five minutes; a larger number tries more places; do that after changing Extract Method or Extract Non-capturing Lambda / IIFE.

## Attacks

`mise run corpus` repeats the attacks of earlier adversarial passes, and `mise run random-attacks` attacks new random programs; see [the attack corpus](corpus.md).
`./build-and-test` runs neither; CI runs both every night.

## Katas

A kata, under `tests/katas/<kata>/`, is a chain of refactorings: an `input/` program and `steps/<name>/`, run in name order.
Each step's `actions.jsonl` holds protocol requests with locations in the previous step's output; several requests in one step are a batch.
Each step's `expected/` holds the files it changed, and the program must pass, and behave as the input does, after every step.
`tennis-chain` runs refactorings on code that another refactoring has just written, such as Inline Function after Extract Method.
`early-returns` splits, inlines, and returns from nested branches.
`tennis1` and `tennis2` are from Emily Bache's [Tennis Refactoring Kata](https://github.com/emilybache/Tennis-Refactoring-Kata), under the MIT license in its directory.
