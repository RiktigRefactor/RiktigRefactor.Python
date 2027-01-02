This repo implements the Python side of RiktigRefactor.
The [specification](https://github.com/RiktigRefactor/riktigrefactor.spec) is the source of truth.
Read its `README.md`, `correctness-and-refusal-principles.md`, and the page for the refactoring before you change behavior.
Soundness comes before completeness: refusing is always acceptable, and wrong output never is.
A refactoring gets its ✅ only by the steps in [hardening.md](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hardening.md).

## Building and testing

- "Build" or "test" means `./build-and-test`; also run it before each commit.
  While working, pytest arguments filter it: `./build-and-test -q -k "extract_method or extract-method"` (unit tests use underscores, case tests hyphens).
- Run `mise run quick-check` before every push; it takes seconds.
  Without `mise`: `npm install -g @jdxcode/mise`.
- `./run ARGS` runs the CLI from source.

## Architecture

Standard library only, with no third-party run-time dependencies.
Edits are text-span replacements from `ast` positions, so everything outside them is preserved exactly.
`ast` columns are UTF-8 bytes; protocol columns are Unicode scalar values.
Test dependencies are [deliberately unpinned](UPDATING_DEPENDENCIES.md#test-dependencies); do not pin them.

Module docstrings say what each module does.
[semantic-model.md](docs/semantic-model.md) describes the binding model, and [effects.md](docs/effects.md) what a refactoring does to a program.

- Each refactoring is in the module of its name, ends with its `DESCRIPTOR`, and is listed in `refactorings.py`.
- Fix a behavior change in the checker of its effect, for every refactoring with that effect (`tests/test_effects_are_checked.py` holds the table).
- Ask `Target` (`target_python.py`) about the checked code's Python.
  Never compare `sys.version_info`, call `compile` or `symtable`, or read `builtins` or a standard module elsewhere to learn about it; only what this code itself needs, such as the shape of `ast` nodes, may ask the running Python.
- Ask `Target` named questions about standard library objects (`is_subclass`, `mro_of`); never handle the live object.
  Only `Target` uses `library_of_the_running_python.py` and `module_attributes.py`.
- Only the command line and the MCP server choose a Python version; the library and most tests use the running one.
  A test of what users get has the marker `projects_name_their_python`, or a `riktig.toml` when it starts a process.
- Only `name_meanings.py` decides what a name or dotted path is; never follow an import or path to a module, function, or class any other way.
  Ask its `uses_of` for uses of a Python function that makes a change unsafe, such as `getattr`; never match the spelling.
- Never search the text of a file to learn whether the program uses a name: comments and docstrings then count, and escapes do not.
  Ask `words_of_code` (`spelled_names.py`).
- A refactoring that adds, deletes, moves, or re-signs a global or method asks `members_with_a_role.py`, or refuses such names itself.
  One that moves code to another function or module asks `callers_module.py`; to another module, or adds a global, also `names_set_from_outside.py`.
  One that renames, removes, moves, or re-signs a declaration reports `visible-outside-workspace`.
- The `*_allow_list.py` modules list the accepted syntax, with reasons; new syntax goes there only after a reason is found.
- `docs/hazards.md` answers every hazard of the specification for non-experimental refactorings; Extract Method's answers are in `docs/extract-method.md`.
- Some tables are derived from the running Python by tests.
  When a new version fails `tests/test_names_looked_up.py`, run it with `RIKTIG_WRITE_EXPECTED=1` and read the difference.
  Never trust a library call that the tests do not derive.
- Batch mode is switched off for users (`batch_switch.py`); do not mention it in user docs.
  Test it with `run_actions_together`, or the fixture `batch_switched_on` for the command and MCP tool.

## Decisions already made

- Rename covers names (including module globals and imports), methods whose every use is proven to be on their class family, and `self.name` attributes of closed classes.
  `trustTypeHints` lets hints identify other objects, with a warning at each.
  Other attributes are refused.
- Extract Non-capturing Lambda / IIFE generates a function that captures nothing from enclosing functions: locals are passed in, and written ones that are read later are returned.
  It must have no free variables (verify with `symtable`).
- There is no Remove Unused Import: an import can run any code, so whether removing it is safe can be proven only in easy cases, and ruff (`F401`) already removes unused imports.
- Develop for the latest Python (3.15 now); the code must work on 3.7 and later, and the copy that `npm/older_python.py` makes on 3.5 and 3.6.
- A change is checked against one Python version only, and the docs say so.
- The PyPI package and import are `riktigrefactor`; the command is `riktig-py`.

## Test cases

See [building-and-testing.md](docs/building-and-testing.md#test-cases) and the [specification's format](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/test-case-format.md).
Every `input/` and `expected/` is a complete program, run from `main.py`, that raises if its behavior is wrong.
Create `expected/` with `RIKTIG_WRITE_EXPECTED=1`, then confirm that it preserves behavior.
Edge cases set `"naiveShouldFail": true` to prove that the assertion detects the problem.

## Python

Above all, a name must not mislead: a reader should not need its use or implementation to understand it, even if that makes it long.
Rename rather than comment on what something is or does.
Use the conditional expression only in very simple cases.

## Conventions

- Commits: see [CONTRIBUTING.md](CONTRIBUTING.md).
  Make one commit per purpose, especially separating refactoring from behavior changes.
- Always obscure secrets, especially in saved screenshots.
- Keep durable guidance in this file or a skill, never in Claude Code's persistent memory.
- Track remaining work in [TODO.md](TODO.md), and open decisions and cross-repo work in the [Spec's TODO.md](https://github.com/RiktigRefactor/RiktigRefactor.Spec/blob/main/TODO.md), not in the claude.ai project's to-do doc.
  Delete what is done.

## Cloud sessions

- `gh pr create` is blocked (GraphQL); use `gh api repos/OWNER/REPO/pulls -f title=... -f head=... -f base=main -f body=...`.
- The network proxy must allow `pypi.org`, `files.pythonhosted.org`, and `conda.anaconda.org` (for `quick-check`).

## Working rules

- Think before coding: state assumptions, surface tradeoffs, push back when warranted.
- Simplicity first: minimum code, nothing speculative.
- Surgical changes: touch only what you must, and clean up only your own mess.
- Goal-driven execution: define success criteria, and loop until verified.
