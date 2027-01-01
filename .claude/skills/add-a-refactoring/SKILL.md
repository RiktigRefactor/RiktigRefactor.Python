---
name: add-a-refactoring
description: Use whenever adding a new refactoring to riktig-py, to find every place that has to know about it.
---

# Add a refactoring

Read the specification's `README.md`, `correctness-and-refusal-principles.md`, and the refactoring's page first.

## Code

- [ ] `src/riktigrefactor/<name>.py`: `<name>(request, workspace)`, decorated with `returning_refusals`, calling `check_selection_pattern` and verifying its edits.
- [ ] The same module ends with its `DESCRIPTOR = RefactoringDescriptor(...)` (see `refactoring_descriptor.py`): name, help, `AtCursor()` or `OverRange("the ...")`, request class, run function, and, when it has options, how to build the request from protocol options and from command-line arguments.
  Copy the descriptor of a similar refactoring.
- [ ] `refactorings.py`: the module's `DESCRIPTOR` in `REFACTORINGS`.
  The command line, batch mode, and `tests/test_cases.py` read this list, so they need no other change.
- [ ] `tool_descriptions.py`: what the MCP server says about it, and its options.
- [ ] `protocol.py`: the request class and any option parsing.
- [ ] `selection_pattern.py`: a new request class that takes a range goes in `check_selection_pattern`, or it fails at run time.
- [ ] `__init__.py`: export the request like the others.
- [ ] `explanations.py`: every new refusal or warning code, with its meaning and next steps; every new warning code also in `warning_kinds.py`.

A refactoring that adds an import statement asks what that loads and where it is found: `MarkerImport` in `override_marker_import.py` shows the checks, for a file of the workspace that hides a module that the import loads, code that asks what is loaded, `__path__`, and a file that runs as a script.

A request whose location is not `position`, or `start` and `end`, plus `additional_occurrences`, needs a change in `batch.py`.

## Tests

Tests fail until the first three are done.

- [ ] `tests/cases/<name>/`: success cases and a case per refusal.
- [ ] Give a case that needs newer syntax or library names a `minimumPythonVersion`.
- [ ] `tests/naive.py`: the naive implementation that edge cases must defeat, and its entry in `NAIVE_IMPLEMENTATIONS` in `tests/test_cases.py`.
- [ ] RiktigRefactor.FuzzTesting (a sibling clone, `../RiktigRefactor.FuzzTesting`): places to try the refactoring in `RiktigRefactor.FuzzTesting/Curation/find_refactoring_sites.py` (fresh-name options are filled in `CandidateGenerator.WithFreshNames`), and code in the tiny project of `RiktigPyIntegrationTests.cs` that riktig-py accepts it on.
  Its `CurationHasPlacesToTryEveryRefactoringOfRiktigPy` test fails until then.
  If the refactoring cannot be fuzzed soundly, give the reason in `RefactoringsNotFuzzed.cs` instead.
  Run that repo's `./build-and-test` (about 2 minutes) and commit there too.
- [ ] A batch test that combines it with a refactoring that could interact with it.
- [ ] Extend a kata in `tests/katas/` if it fits.

Run `./build-and-test`: it is the only way to run every test, and takes about 2.5 minutes.
Before every push, run what fails most often and takes a minute:

- `mise mypy`;
- `python -m pytest --collect-only -q`;
- the tests about every refactoring: `test_commit.py`, `test_cli.py`, `test_can_start.py`, `test_doctor.py`, `test_mcp.py` and `test_explanations.py`;
- `test_cases.py -k <name>` on the newest and the oldest Python that you have, since annotations, syntax and `argparse` differ.

`test_commit.py` takes the first case of each refactoring in alphabetical order, so that one has to run on every version.

For a quick check while working, run the test files you touched with `python -m pytest -q <files>` in `.venv`.

## Documentation

- [ ] `docs/<name>.md`, and `docs/limitations.md`.
- [ ] `README.md` (its section; the status table is generated) and `docs/library.md`.
- [ ] `RIKTIG_WRITE_EXPECTED=1 python -m pytest tests/test_refactoring_lists.py`, then `mise run mdsnippets`, which updates the status table.
  A title that differs from the one in commit messages goes in that test file.
- [ ] `src/riktigrefactor/SKILL.md`: one row, in the table for its status.

## Background

- Problem: batch mode accepted only two of the refactorings, because nothing said that a new one had to be added to it.
- Tried: adding this checklist and a test that batch accepts every command-line refactoring.
- Problem: the adversarial pass on Add Override Marker of 2026-12-30 broke it 7 times through the import that it adds, and found two older refactorings that add an import with the same gap.
- Tried: the paragraph above about refactorings that add an import.
- Result: refactorings were still added in several hand-written lists (command line, batch, test cases), and six went unfuzzed.
- Tried: one descriptor per refactoring module, listed once in `refactorings.py`, which the command line, batch mode, the tests, and a FuzzTesting test read.
- Result: not yet known.

- Problem: the list left out `selection_pattern.py`, and said nothing about older Python versions, which pushes didn't test.
- Tried: adding these steps from what the author of a new refactoring learned.
- Result: the older versions were still found out late, by hand; now every pull request tests them.
