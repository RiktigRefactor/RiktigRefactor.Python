# RiktigRefactor.Python

**Safe refactoring, built for AI agents.**

[![Build and test](https://github.com/RiktigRefactor/RiktigRefactor.Python/actions/workflows/build-and-test.yml/badge.svg)](https://github.com/RiktigRefactor/RiktigRefactor.Python/actions/workflows/build-and-test.yml)
![Status: early development](https://img.shields.io/badge/status-early%20development-orange)
[![npm](https://img.shields.io/npm/v/riktig-py)](https://www.npmjs.com/package/riktig-py)

*Riktig* means "correct" in Swedish/Norwegian.

RiktigRefactor is a family of refactoring tools that always preserve behavior, including in weird edge cases, in untested code, and in very large and complicated code.<!-- include: https://raw.githubusercontent.com/RiktigRefactor/.github/main/profile/about.include.md -->
The bar: select an arbitrary chunk in the middle of a 10,000-line method, extract a new method, and ship to production without worry.

When Riktig cannot prove a transformation is safe, it refuses with a clear reason instead of guessing.<!-- endInclude -->

This is the Python implementation of the [RiktigRefactor specification](https://github.com/RiktigRefactor/riktigrefactor.spec).
It uses only the Python standard library.

**One version of Python at a time:** Riktig checks a change against one version of Python, the one that the project names or that [you choose](#choose-the-python-version).
If your project targets several versions, Riktig does **not** ensure that the changes are valid on all of them: run your tests on the others.

## Install

Installing needs Node.js 22 or later; running needs Python 3.5 or later.

```shell
npm install -g riktig-py
riktig-py install
```

`riktig-py install` prints instructions that you give your AI agent, to install a `riktig-py` skill.
The skill runs `riktig-py skill`, which prints the agent instructions for the installed version.

For the latest prerelease, install `riktig-py@next`.
Set `RIKTIG_NO_UPDATE_CHECK=1` to turn off the daily check for a newer version.

`riktig-py` starts with the first Python 3.5 or later among `RIKTIG_PYTHON`, the active virtual environment, `py -3` (Windows), `python3`, and `python`.
End-of-life versions are supported on purpose: projects stuck on them need refactoring before they can upgrade.

Without Node.js, `pip install riktigrefactor` gives the same command, and needs Python 3.7 or later.

Tutorial: [Gilded Rose](https://github.com/RiktigRefactor/RiktigRefactor.Tutorial.GildedRose).

## Choose the Python version

Riktig checks your code as one Python version does.
It uses the one that `pyproject.toml`, `setup.cfg`, or `setup.py` names exactly, such as `requires-python = "==3.8.*"`.
Otherwise it refuses until you choose one, usually the lowest that the project supports, with `--python 3.8` or this setting in `pyproject.toml`:

```toml
[tool.riktig]
python = "3.8"
```

Without `pyproject.toml`, put the `python` line in `riktig.toml` in the project's root.
That Python must be installed; see [the Python version](docs/command-line.md#the-python-version).

## Using it

```shell
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count
```

See [the command line](docs/command-line.md), [the library](docs/library.md), and [refusals and limitations](docs/limitations.md).

`riktig-py mcp` runs an [MCP](https://modelcontextprotocol.io/) server on stdin and stdout; see [the MCP server](docs/mcp.md).
To add it to Claude Code:

```shell
claude mcp add riktig-py -- riktig-py mcp
```

## Refactorings

<!-- include: refactoring-status. path: /docs/refactoring-status.include.md -->
| Refactoring | Status |
|---|:-:|
| [Rename](docs/rename.md) | ✅ |
| [Move to Module Level](docs/move-to-module-level.md) | 🟡 |
| [Inline Variable](docs/inline-variable.md) | 🟡 |
| [Split Variable](docs/split-variable.md) | 🟡 |
| [Convert to Instance Method](docs/convert-to-instance-method.md) | 🟡 |
| [Remove Dead Assignment](docs/remove-dead-assignment.md) | 🟡 |
| [Return from Each Branch](docs/return-from-each-branch.md) | 🟡 |
| [Replace Parameter with Value](docs/replace-parameter-with-value.md) | 🟡 |
| [Introduce Parameter](docs/introduce-parameter.md) | 🟡 |
| [Remove Unused Returned Value](docs/remove-unused-returned-value.md) | 🟡 |
| [Reorder Parameters](docs/reorder-parameters.md) | 🟡 |
| [Add Override Marker](docs/add-override-marker.md) | 🟡 |
| [Add Type Annotation](docs/add-type-annotation.md) | 🟡 |
| [Change Type Annotation](docs/change-type-annotation.md) | 🟡 |
| [Unroll Loop](docs/unroll-loop.md) | 🟡 |
| [Simplify Constant Condition](docs/simplify-constant-condition.md) | 🟡 |
| [Remove Unused Import](docs/remove-unused-import.md) | 🟡 |
| [Introduce Guard Clause](docs/introduce-guard-clause.md) | 🟡 |
| [Split And-Condition](docs/split-and-condition.md) | 🟡 |
| [Join Nested Ifs](docs/join-nested-ifs.md) | 🟡 |
| [Consolidate Duplicate Conditional Fragments](docs/consolidate-duplicate-conditional-fragments.md) | 🟡 |
| [Move Statement into Branches](docs/move-statement-into-branches.md) | 🟡 |
| [Chain Exclusive Ifs](docs/chain-exclusive-ifs.md) | 🟡 |
| [Collapse Else-If](docs/collapse-else-if.md) | 🟡 |
| [Expand Else-If](docs/expand-else-if.md) | 🟡 |
| [Introduce Empty Conditional](docs/introduce-empty-conditional.md) | 🟡 |
| [Remove Empty Conditional](docs/remove-empty-conditional.md) | 🟡 |
| [Replace Condition with Known Value](docs/replace-condition-with-known-value.md) | 🟡 |
| [Replace Duplicate Method (Python: function)](docs/replace-duplicate-function.md) | 🟡 |
| [Move to Module](docs/move-to-module.md) | 🟡 |
| [Extract Object from Arguments](docs/extract-object-from-arguments.md) | 🟡 |
| [Inline Function](docs/inline-function.md) | 🟡 |
| [Extract Non-capturing Lambda / IIFE](docs/extract-iife.md) | ✅ |
| [Extract Method](docs/extract-method.md) | ✅ |
| [Extract Generator](docs/extract-generator.md) | 🟡 |
| [Extract Constant](docs/extract-constant.md) | 🟡 |
| [Extract Variable](docs/extract-variable.md) | 🟡 |
| [Make Method Static](docs/make-method-static.md) | 🟡 |
| [Move Static Member](docs/move-static-member.md) | ✅ |
| [Change Comment](docs/change-comment.md) | 🟡 |
| [Remove Comment](docs/change-comment.md) | 🟡 |
<!-- endInclude -->

✅ available · 🟡 experimental: may change behavior of your program

The 🟡 refactorings run only with [`--experimental`](docs/command-line.md#experimental-refactorings).

### Rename

Rename renames a local, parameter, function, class, or module-level name and every reference to it across the workspace, including through imports.
It also renames a method, with its overrides, or a `self.name` instance attribute when every use of it can be seen, or [with an option](docs/rename.md#type-hints), when type hints say what the objects are.

#### Before

Rename `total` to `grand_total`:

```python
def total(items):
    return sum(items)


def receipt(items):
    return f"Total: {total(items)}"
```

#### After

```python
def grand_total(items):
    return sum(items)


def receipt(items):
    return f"Total: {grand_total(items)}"
```

See more details in [docs/rename.md](docs/rename.md).

### Extract Non-capturing Lambda / IIFE

Extract Non-capturing Lambda / IIFE wraps a selected expression, or whole statements, in an immediately-invoked lambda or function that captures nothing from enclosing function scopes.
Every local it reads becomes a parameter, and every local it writes that the rest of the function reads is returned and assigned back.

#### Before

```python
def step(a, b):
    a += 1
    b = a * 2
    return a, b
```

#### After

```python
def step(a, b):
    def _extracted1(a):
        a += 1
        b = a * 2
        return a, b

    a, b = _extracted1(a)
    return a, b
```

An expression becomes `(lambda subtotal, shipping: subtotal + shipping)(subtotal, shipping)`.

See more details in [docs/extract-iife.md](docs/extract-iife.md).

## Reporting issues

[Open an issue](https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/new/choose); `riktig-py report-issue` drafts one with your environment, and sends nothing.
`riktig-py doctor --workspace .` checks that riktig-py can refactor a project, and that an agent can find its skill.

## Building and testing

Run `./build-and-test`; see [CONTRIBUTING.md](CONTRIBUTING.md).
