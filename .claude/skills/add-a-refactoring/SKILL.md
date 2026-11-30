---
name: add-a-refactoring
description: Use whenever adding a new refactoring to riktig-py, to find every place that has to know about it.
---

# Add a refactoring

Read the specification's `README.md`, `principles.md`, and the refactoring's page first.

## Code

- [ ] `src/riktigrefactor/<name>.py`: `<name>(request, workspace)`, decorated with `returning_refusals`, calling `check_selection_pattern` and verifying its edits.
- [ ] `protocol.py`: the request class and any option parsing.
- [ ] `__init__.py`: export the request and its codes like the others.
- [ ] `cli.py`: the subcommand and its options.
- [ ] `batch_refactorings.py`: one entry.
  A test fails without it.
  Batch maps `position`, or `start` and `end`, and `additional_occurrences`; a request with any other location needs a change in `batch.py`.
- [ ] `refusal-codes.md`: every new code.

## Tests

- [ ] `tests/cases/<name>/`: success cases and a case per refusal.
- [ ] `tests/test_cases.py`: the entry in `REFACTORINGS`.
- [ ] `tests/naive.py`: the naive implementation that edge cases must defeat.
- [ ] A batch test that combines it with a refactoring that could interact with it.
- [ ] Extend a kata in `tests/katas/` if it fits.

## Documentation

- [ ] `docs/<name>.md`, and `docs/limitations.md`.
- [ ] `README.md`, `docs/command-line.md`, `docs/library.md`.
- [ ] `src/riktigrefactor/SKILL.md`.
- [ ] `AGENTS.md`: the architecture list.

## Background

- Problem: batch mode accepted only two of the refactorings, because nothing said that a new one had to be added to it.
- Tried: adding this checklist and a test that batch accepts every command-line refactoring.
- Result: not yet known.
