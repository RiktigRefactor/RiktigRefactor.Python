# Plan: check older projects through a probe

Goal: use newer Python in our own code, without dropping the projects on older versions.

## Design

- The engine runs on the last 4 minor versions of Python, making those a runtime depedency.
- A project on one of these versions is checked directly, by an engine on the project's own Python, as today.
- A project on an older version is checked by an engine on the newest of the 4 that is installed.
  A small probe runs on the project's Python and answers what depends on it.
  If none of the 4 is installed, refuse and say how to install one.
- `RIKTIG_PYTHON` names only the project's Python.
  The engine's Python is found by its version, also by the npm launcher, which today tries nothing else when `RIKTIG_PYTHON` is set.
- The same refactorings are supported on all versions of Python.
- Direct runs and the probe share the code that answers, so that they cannot drift apart.
  That code must run on Python 3.5 without the converter in `npm/`, so it stays in old-style Python: type comments, no f-strings.
- One question per round trip, with the answers remembered in memory.
  The prototype showed that batches and tables per version are not needed.

## Steps

Each step is one or more small pull requests.
Steps 1 to 4 do not change what users see; step 5 changes everything at once, with no fallback to a direct run and no release in between.

### 1. Move the remaining lookups behind `Target`

In [target_python.py](src/riktigrefactor/target_python.py), in this order:

1. Let `Workspace.load` take the target, as `source_files.py` and `enclosing_project.py` read `STANDARD_LIBRARY_MODULES` before there is a `Workspace`.
1. `STANDARD_LIBRARY_MODULES` in `standard_library.py`.
   Without it, a third-party `tomllib` or `compression` counts as standard, and Add Type Annotation accepts what it must refuse.
   No test case shows this yet; add one.
1. The table in `implicit_submodules.py`, which causes wrong accepts for 3.5 and 3.6.
1. Which code parses: `syntax_trees.parse` also gets pieces of code, such as types in strings, which a newer Python may accept and the target not.
1. Keywords, for checking a new name: the `keyword` entries of `NOT_MOVED_YET` in [test_only_the_target_knows_its_version.py](tests/test_only_the_target_knows_its_version.py).
   Most check in a function that does not get the workspace.
1. The table in `names_looked_up.py`.
1. `simplify_constant_condition.py`, which evaluates literal conditions with the running Python, with warnings as errors.

In the prototype, the last four changed only refusal codes and messages.

### 2. Make the shared code run on Python 3.5 as it is

- Gather the code that answers for the running Python in modules that import nothing else of ours.
- Add a check that each of them compiles and imports on 3.5, and keep `ruff --fix` from modernizing them, which broke the prototype once.

### 3. Add the probe

- Start it with `-I`; never run code of the workspace, nor a Python that is inside the workspace.
- Give its failures an exception of their own, not `RefusalError`.
  `Workspace.load` skips some files that do not parse, and in the prototype it took a failing probe for that, so Rename missed a file.
- Give it a timeout.
- Let it confirm that the project's Python parses each file to the same syntax tree as the engine's, and refuse if not.
- Pass on `RecursionError`, and the `TypeError` that `issubclass` raises for some protocols.
- Keep the process as long as the `Target`: descriptions of classes that no name leads to (such as C base classes) work only in it, so never keep them for another process.
- Annotations hold constants that JSON lacks, such as `bytes`.
- `has_module` is about what is installed for the project.

### 4. Compare the probe with direct runs

A hidden setting turns the probe on.
Do this before deleting anything, as the direct runs on old versions are the best check of the probe's answers.

Done when:

- An engine on 3.12 gives the same verdicts and edits with and without a probe on 3.12, for all cases and the corpus.
- Engines on 3.12 and on 3.15, each with a probe on 3.5, 3.8, and 3.11, give those of a direct run on that version, or refuse.
- The same holds on Windows, through the MCP server, and for projects with installed packages, none of which the prototype tried.
- The handwritten programs of the prototype are test cases.

### 5. Switch to the probe and raise the minimum to 3.12

In one release:

- Use the probe for projects on 3.11 and older, and remove the hidden setting.
- Find the engine's Python by its version, in the npm launcher too.
- Raise `requires-python` to 3.12, and do [the clean-ups](TODO-3.12.md) that this allows, such as deleting the converter in `npm/`.
- Update [the Python version](docs/command-line.md#the-python-version) and the install instructions in the docs, and [Standalone](https://github.com/RiktigRefactor/RiktigRefactor.Spec/blob/main/correctness-and-refusal-principles.md#standalone) in the specification.

Then start using the newer syntax.
From then on, users on 3.11 and older need a newer Python as well, to run the engine.
Until then, the code must still run on 3.7, and on 3.5 through the converter.

## Known differences

- New refusals on 3.5, where Python 3.15 cannot parse the code: `async` as a name, and `f(x for x in y,)`.
- 29 of 29,786 attacks of the corpus get another refusal code on 3.8, probably for the positions of nodes.
  Find out why in step 4.

## Prototype

The branch [probe-prototype](https://github.com/RiktigRefactor/RiktigRefactor.Python/tree/probe-prototype) is for reading, not for merging.
`tests/verdicts_for_comparison.py` there compares two ways to run, and `tests/probe_prototype/` has the handwritten programs.
Delete the branch after step 4.
