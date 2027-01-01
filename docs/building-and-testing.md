# Building and testing

Install [Git](https://git-scm.com/) and [Mise](https://mise.jdx.dev/), then:

```shell
./build-and-test
```

It checks types and runs every test (`build-and-test.cmd` on Windows).
Without Mise, in a virtual environment: `python -m pip install -e ".[dev]"` and `python -m pytest`.

The tool needs Python 3.7 or later and uses only the standard library.
For the npm package, [older_python.py](../npm/older_python.py) makes a copy for 3.5 and 3.6; use [older_python_support.py](../npm/older_python_support.py) for newer standard library features.
To test the copy, run `python npm/older_python.py --with-tests <directory>`, and then pytest there with 3.5 or 3.6.
`mise run quick-check` finds in seconds, on the current Python, 3.7, and 3.5, what would otherwise cost a round of CI.

`mise mypy` checks types as `mypy.ini` says; new code gets no suppression there.
mypy cannot assume a version before 3.10, so only the tests find what 3.7 to 3.9 lack.

`mise run habit-hooks` reports code smells; add `-- --branch main` for only changed files.
`mise run corpus` and `mise run random-attacks` repeat and invent [attacks](corpus.md); CI runs them nightly.

## Publishing

`./release 1.2.3` (or `./release prerelease`) publishes what `origin/main` holds, after all tests and a run of the [tool as a user](https://github.com/RiktigRefactor/RiktigRefactor.FuzzTesting/blob/main/docs/design.md#as-a-user).
It needs `mise exec -- gh auth login` once.
The workflow then raises the patch version; raise the minor or major by hand when the [specification's rule](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/testing-releases-and-telemetry.md) calls for it, with `python3 scripts/release_version.py set 1.3.0`.

## Inline approvals

For multi-line output, the test's docstring is the approved text, and it calls `verify_inline` from `tests/inline_approval.py`.
Start with an empty docstring, run, and approve only correct output.

## Test cases

They live in `tests/cases/<refactoring>/<group>/<case>/`, in the [specification's format](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/test-case-format.md).
In addition:

- The entry point is `main.py`. It must exit 0 and `assert` something that a behavior change breaks, since output is not compared.
- `case.json` also takes `pythonPath` (import roots), `minimumPythonVersion`, and `maximumPythonVersion`.
- Batch cases (`tests/cases/batch/`) have one request per line in `actions.jsonl`.
- A labeled marker gives a [further location](command-line.md#several-locations), such as `# keep: |area`.
- `selectionPattern` in `case.json` marks what comments cannot.
- `RIKTIG_WRITE_EXPECTED=1` writes `expected/`; read it before keeping it.
- Edge cases must fail under the naive implementation in `tests/naive.py`.

The `spec` field cites Language Reference sections as `Python §4.2.2 Resolution of names`, or `Python feature: <name>` where there is no section.

## Enumeration

`tests/test_enumeration.py` tries Extract IIFE and Rename everywhere in `tests/enumeration/`, on a sample by default.
Set `RIKTIG_ENUMERATE_ALL=1` after changing one of them.
Set `RIKTIG_EVERY_PLACE=1` for `tests/test_extract_method_every_place.py` after changing Extract Method or Extract IIFE.

## Katas

`tests/katas/<kata>/` is a chain of refactorings: `input/`, then `steps/<name>/` in name order, each with `actions.jsonl` and `expected/`.
The program must behave as the input after every step.
`tennis1` and `tennis2` are from Emily Bache's [Tennis Refactoring Kata](https://github.com/emilybache/Tennis-Refactoring-Kata), under the MIT license in its directory.
