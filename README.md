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
It uses only the Python standard library: `ast` for syntax and `symtable` for scopes.

**One version of Python at a time:** Riktig checks a change against one version of Python, the one that the project names or that [you choose](#choose-the-python-version).
If your project targets several versions, Riktig does **not** ensure that the changes are valid on all of them: run your tests on the others.

## Install

It needs Node.js 22 or later, to install it, and Python 3.5 or later, to run it.

```shell
npm install -g riktig-py
riktig-py install
```

`riktig-py install` prints instructions for your AI agent to install a `riktig-py` skill, so it knows to use the tool; give them to your agent.
The skill runs `riktig-py skill`, which prints the instructions for AI agents (`SKILL.md`) that match the installed version.

To try the latest prerelease, run `npm install -g riktig-py@next`.

When npm has a newer version, `riktig-py` says so on stderr after it runs; it checks at most once a day.
Set `RIKTIG_NO_UPDATE_CHECK=1` to turn that off.

`riktig-py` starts with the first Python 3.5 or later it finds: `RIKTIG_PYTHON` if it is set, then the active virtual environment, then `py -3` on Windows, then `python3` and `python`.
To check your code, it then runs itself with the version of Python that you choose, if that is another one.

It supports versions of Python that are past their end of life on purpose.
A project that is stuck on one needs tests before it can upgrade safely, and often needs refactoring before it can have tests.

Without Node.js, install the [PyPI package](https://pypi.org/project/riktigrefactor/), which needs Python 3.7 or later and has the same `riktig-py` command:

```shell
pip install riktigrefactor
```

To learn by doing, follow the [Gilded Rose tutorial](https://github.com/RiktigRefactor/RiktigRefactor.Tutorial.GildedRose).

## Choose the Python version

Riktig parses and checks your code as one version of Python does, so it has to know which.
If `pyproject.toml`, `setup.cfg`, or `setup.py` names exactly one version, such as `requires-python = "==3.8.*"`, Riktig uses that.
If they allow several, such as `>=3.8`, or say nothing, it refuses until you choose one, usually the lowest that the project supports.
Save it once for the project, in `pyproject.toml`:

```toml
[tool.riktig]
python = "3.8"
```

or, in a project without that file, in a file `riktig.toml` in its root:

```toml
python = "3.8"
```

or give it with each command, as `--python 3.8`, which wins over the setting.
That Python must be installed; see [the Python version](docs/command-line.md#the-python-version) for where Riktig looks for it.

## Use it from an AI agent over MCP

`riktig-py mcp` runs a [Model Context Protocol](https://modelcontextprotocol.io/) server on stdin and stdout, so an agent can use the refactorings as tools.
It needs no extra packages.
To add it to Claude Code:

```shell
claude mcp add riktig-py -- riktig-py mcp
```

Other MCP clients usually take a configuration such as:

```json
{ "mcpServers": { "riktig-py": { "command": "riktig-py", "args": ["mcp"] } } }
```

There is a tool for each refactoring, such as `extract_method`, plus `explain_refusal` and `list_refactorings`.
See [the MCP server](docs/mcp.md) for how the tools work.

## What it can do

The tool has these refactorings:

| Refactoring | Status |
|---|:-:|
| [Rename](docs/rename.md) | ✅ |
| [Extract Non-capturing Lambda / IIFE](docs/extract-iife.md) | ✅ |
| [Make Method Static](docs/make-method-static.md) | 🟡 |
| [Move Static Member](docs/move-static-member.md) | ✅ |
| [Convert to Instance Method](docs/convert-to-instance-method.md) | 🟡 |
| [Extract Object from Arguments](docs/extract-object-from-arguments.md) | 🟡 |
| [Replace Duplicate Method (Python: function)](docs/replace-duplicate-function.md) | 🟡 |
| [Replace Parameter with Value](docs/replace-parameter-with-value.md) | 🟡 |
| [Reorder Parameters](docs/reorder-parameters.md) | 🟡 |
| [Add Override Marker](docs/add-override-marker.md) | 🟡 |
| [Add Type Annotation](docs/add-type-annotation.md) | 🟡 |
| [Change Type Annotation](docs/change-type-annotation.md) | 🟡 |
| [Introduce Parameter](docs/introduce-parameter.md) | 🟡 |
| [Remove Unused Returned Value](docs/remove-unused-returned-value.md) | 🟡 |
| [Return from Each Branch](docs/return-from-each-branch.md) | 🟡 |
| [Unroll Loop](docs/unroll-loop.md) | 🟡 |
| [Simplify Constant Condition](docs/simplify-constant-condition.md) | 🟡 |
| [Extract Constant](docs/extract-constant.md) | 🟡 |
| [Extract Variable](docs/extract-variable.md) | 🟡 |
| [Inline Function](docs/inline-function.md) | 🟡 |
| [Move to Module Level](docs/move-to-module-level.md) | 🟡 |
| [Remove Dead Assignment](docs/remove-dead-assignment.md) | 🟡 |
| [Inline Variable](docs/inline-variable.md) | 🟡 |
| [Split Variable](docs/split-variable.md) | 🟡 |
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
| [Extract Generator](docs/extract-generator.md) | 🟡 |
| [Move to Module](docs/move-to-module.md) | 🟡 |
| [Extract Method](docs/extract-method.md) | ✅ |
| [Change Comment](docs/change-comment.md) | 🟡 |
| [Remove Comment](docs/change-comment.md) | 🟡 |

✅ available · 🚧 in development · 🟡 experimental: may change behavior of your program · ❌ not yet

The latest adversarial pass over the ✅ refactorings, by Fable (about 10,900 tries, about 4,980 accepted), found two ways to change behavior.
One is fixed, and the other, that recursive code reaches the recursion limit sooner, is a documented [limitation](docs/limitations.md#extract-non-capturing-lambda--iife).
A later check of every [hazard answer](docs/hazards.md) found one more, which is fixed.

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

### Move to Module Level

Moves a nested function that captures nothing, such as one made by Extract Non-capturing Lambda / IIFE, out to module level.
See [docs/move-to-module-level.md](docs/move-to-module-level.md).

### Remove Dead Assignment

Deletes an assignment to a local variable that is never read.
See [docs/remove-dead-assignment.md](docs/remove-dead-assignment.md).

### Inline Variable

Replaces the uses of a variable that is assigned once with its value.
See [docs/inline-variable.md](docs/inline-variable.md).

### Split Variable

Gives one assignment of a local that is assigned more than once, and the reads that only it reaches, a new name.
See [docs/split-variable.md](docs/split-variable.md).

### Return from Each Branch

Replaces `name = value` at the end of each branch of an `if` statement with `return value`, when `return name` comes right after the `if`.
See [docs/return-from-each-branch.md](docs/return-from-each-branch.md).

### Replace Parameter with Value

When every call passes the same literal for a parameter, assigns it in the body and drops the parameter and the arguments.
See [docs/replace-parameter-with-value.md](docs/replace-parameter-with-value.md).

### Introduce Parameter

Turns an expression in a function into a parameter, and passes the expression at every call, or makes it the default value.
See [docs/introduce-parameter.md](docs/introduce-parameter.md).

### Remove Unused Returned Value

Takes a value that no caller reads out of every `return` of a function, and out of every call.
See [docs/remove-unused-returned-value.md](docs/remove-unused-returned-value.md).

### Add Override Marker

Puts `@override` on a method that certainly overrides one of a base class, or on each such method of a class, and adds the import of the marker.
See [docs/add-override-marker.md](docs/add-override-marker.md).

### Add Type Annotation

Adds the types that you give to the parameters and the returned value of a function, or to a variable or an attribute, and proves that the program runs the same; a type checker says whether they are right.
See [docs/add-type-annotation.md](docs/add-type-annotation.md).

### Change Type Annotation

Gives a parameter, a returned value, a variable or an attribute that has a type another one, such as `dict[str, int]` instead of `dict`, and proves that the program runs the same.
See [docs/change-type-annotation.md](docs/change-type-annotation.md).

### Reorder Parameters

Changes the order of a function's parameters and updates every call, by position where the order of evaluation cannot matter and by keyword elsewhere.
See [docs/reorder-parameters.md](docs/reorder-parameters.md).

### Unroll Loop

Replaces a small `for` loop over `range(...)` or a tuple of literals with one copy of its body per value, each after an assignment to the loop variable.
See [docs/unroll-loop.md](docs/unroll-loop.md).

### Simplify Constant Condition

Replaces an `if` statement or `elif` clause whose condition literals decide, such as `if 1 == 1:`, with the branch that runs, and shortens a condition such as `True and a`.
See [docs/simplify-constant-condition.md](docs/simplify-constant-condition.md).

### Convert to Instance Method

Makes a module-level function a method of the class whose `self` every call passes, the reverse of Move to Module Level.
See [docs/convert-to-instance-method.md](docs/convert-to-instance-method.md).

### Make Method Static

Turns a method of a closed class into a `@staticmethod` that takes its receiver, and rewrites each `self.m(args)` to `Class.m(self, args)`.
See [docs/make-method-static.md](docs/make-method-static.md).

### Move Static Member

Moves a `@staticmethod` or a constant class attribute to another closed class, in the same file or another module (`--create-target` makes the module), and rewrites `Source.name` to `Target.name`, adding the import each user file needs.
Module-level functions use [Move to Module](docs/move-to-module.md) instead.
See [docs/move-static-member.md](docs/move-static-member.md).

### Extract Constant

Moves a literal, such as a lookup table `{0: "Love", 1: "Fifteen"}[points]`, to a new module-level constant.
See [docs/extract-constant.md](docs/extract-constant.md).

### Extract Variable

Assigns a selected expression to a new variable just before its statement, and uses the variable in its place, when moving the evaluation earlier cannot be observed.
See [docs/extract-variable.md](docs/extract-variable.md).

### Inline Function

Replaces a call of a module-level function with its body, or every call and the `def` with `--inline-all`.
See [docs/inline-function.md](docs/inline-function.md).

### Remove Unused Import

Deletes an import of a name that nothing uses, when not running it cannot be observed.
See [docs/remove-unused-import.md](docs/remove-unused-import.md).

### Introduce Guard Clause

Un-nests an `if` by leaving early with `return`, `continue`, or the jump that a branch already ends with.
See [docs/introduce-guard-clause.md](docs/introduce-guard-clause.md).

### Split And-Condition

Turns `if a and b:` without `else` into `if a:` with `if b:` inside it.
See [docs/split-and-condition.md](docs/split-and-condition.md).

### Join Nested Ifs

Turns `if a:` whose body is only `if b:`, neither with `else`, into `if a and b:`.
See [docs/join-nested-ifs.md](docs/join-nested-ifs.md).

### Consolidate Duplicate Conditional Fragments

Removes the statement that every branch of an `if`/`elif`/`else` ends with, and puts one copy after the `if`.
See [docs/consolidate-duplicate-conditional-fragments.md](docs/consolidate-duplicate-conditional-fragments.md).

### Move Statement into Branches

Moves the statement after an `if`/`elif`/`else` to the end of each branch, the opposite of Consolidate Duplicate Conditional Fragments.
See [docs/move-statement-into-branches.md](docs/move-statement-into-branches.md).

### Chain Exclusive Ifs

Joins an `if` statement with the next one into an `if` / `elif` chain, when both compare one local variable with different literals.
See [docs/chain-exclusive-ifs.md](docs/chain-exclusive-ifs.md).

### Collapse Else-If

Turns an `else:` that holds only an `if` into an `elif`.
See [docs/collapse-else-if.md](docs/collapse-else-if.md).

### Expand Else-If

Turns an `elif` into an `else:` that holds an `if`.
See [docs/expand-else-if.md](docs/expand-else-if.md).

### Introduce Empty Conditional

Puts `if condition: pass` with `else: pass` before a statement, as the first step of [lifting a condition](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/recipes.md#the-same-condition-is-tested-again-and-again-in-nested-code).
See [docs/introduce-empty-conditional.md](docs/introduce-empty-conditional.md).

### Remove Empty Conditional

Deletes an `if` whose branches hold only `pass`, or the clauses at its end that do, such as `else: pass`.
See [docs/remove-empty-conditional.md](docs/remove-empty-conditional.md).

### Replace Condition with Known Value

Writes `True` or `False` for a condition that an `if` around it already decided.
See [docs/replace-condition-with-known-value.md](docs/replace-condition-with-known-value.md).

### Extract Generator

Moves statements that yield into a nested generator function, and delegates to it with `yield from`.
See [docs/extract-generator.md](docs/extract-generator.md).

### Replace Duplicate Function

Points every call of a function at an identical one in the same file, and deletes the duplicate.
See [docs/replace-duplicate-function.md](docs/replace-duplicate-function.md).

### Move to Module

Moves a module-level function to another module, which `--create-target` makes, and updates the imports of it and in it.
See [docs/move-to-module.md](docs/move-to-module.md).

### Extract Method

Moves a selected expression, or whole statements, into a new function of the module that captures nothing, and calls it in their place.
See [docs/extract-method.md](docs/extract-method.md).

### Extract Object from Arguments

Groups some parameters of a function into a new frozen dataclass (Introduce Parameter Object), and updates its calls.
See [docs/extract-object-from-arguments.md](docs/extract-object-from-arguments.md).

### Change Comment and Remove Comment

Replaces a comment with the one you give, or deletes it, and proves that the program stays the same.
See [docs/change-comment.md](docs/change-comment.md).

## Using it

After [installing it](#install), for example:

```shell
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count
```

See [the command line](docs/command-line.md) for the options and exit codes, [the MCP server](docs/mcp.md), [the library](docs/library.md) for using it from code, and [refusals and limitations](docs/limitations.md).

## Reporting issues

Report a problem with riktig-py at <https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/new/choose>.
`riktig-py report-issue` prints a draft issue with your version and environment filled in; it sends nothing, so you decide what to share.
`riktig-py doctor --workspace .` checks that riktig-py can refactor in a project, and that an AI agent can find its skill; see [command line](docs/command-line.md#doctor).

## Building and testing

```shell
./build-and-test
```

For more information, see [CONTRIBUTING.md](CONTRIBUTING.md).
