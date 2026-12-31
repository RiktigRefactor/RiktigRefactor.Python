---
name: riktig-py
description: Use when renaming, extracting, inlining, or moving Python code. riktig-py makes behavior-preserving refactorings, or refuses.
---

# riktig-py

For the refactorings below, prefer this tool over editing by hand.
Its output preserves behavior (unless you pass an `--allow-...` option or `--experimental`); a hand edit might not.

## When to refactor

Use the tool for every change that one of these refactorings covers, also when the edit looks easy: it needs no tests to show that nothing broke.
Refactor for a reason (to make the next change easy, to make code testable, or to understand it), in small steps, and before changing behavior.
When the user asked only for a fix or a feature, make only the refactorings that it needs, and say which.

| You want to | Use |
| --- | --- |
| Say what something is | `rename`, `extract-variable`, `extract-constant` |
| Shorten a long function | `extract-method`, after `split-variable` or `extract-iife` where it is refused |
| Test one part of a function | `extract-method`, then `make-method-static` if it needs no object |
| Put behavior where its data is | `make-method-static`, `move-static-member`, `convert-to-instance-method` |
| Remove duplication | `replace-duplicate-function`, `consolidate-duplicate-conditional-fragments`, `extract-constant` |
| Simplify a signature | `extract-object-from-arguments`, `replace-parameter-with-value`, `reorder-parameters`, `introduce-parameter`, `remove-unused-returned-value` |
| Say what types a function takes and returns | `add-type-annotation`, or `change-type-annotation` where a type says too little |
| Say which methods override one of a base class | `add-override-marker` |
| Untangle conditions | `split-and-condition`, `join-nested-ifs`, `chain-exclusive-ifs`, `return-from-each-branch`, `collapse-else-if`, `remove-empty-conditional` |
| Specialize code for one case, then simplify it | `inline-function`, `unroll-loop`, `simplify-constant-condition` |
| Remove a needless layer | `inline-function` |
| Correct a comment, or delete one that says what the code says | `change-comment`, `remove-comment` |
| Give each case of a nested tangle its own branch | `introduce-empty-conditional`, `move-statement-into-branches`, `replace-condition-with-known-value`, `simplify-constant-condition`, `remove-empty-conditional`, `collapse-else-if` |

For when each one helps, and when to leave the code alone, see [When and why to refactor](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/when-and-why.md).
One refactoring is often only a step: the [recipes](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/recipes.md) say how to combine them, by the problem in the code.

## Refactorings

| Command | Location | What it does |
| --- | --- | --- |
| `rename --new-name NAME` | cursor | Renames a local, parameter, function, class, module-level name, method (with its overrides), or `self.name` attribute, with its references. |
| `extract-iife [--all --new-name NAME]` | range | Wraps an expression or whole statements in an immediately-invoked function that captures nothing; `--all` makes one local function `NAME` for an expression, and calls it at every occurrence in the function. |
| `move-static-member --target CLASS [--create-target] [--allow-import-changes] [--allow-open-class]` | cursor on the member name, or on a `Source.name` use | Moves a `@staticmethod` or constant class attribute to another closed class (`CLASS` or `module.CLASS`), rewrites `Source.name` to `Target.name`, and adds `from module import CLASS` to each user file; `--create-target` creates the module, and `--allow-import-changes` allows imports that may run code. |
| `extract-method --new-name NAME [--allow-repeated-truth-tests]` | range | Moves an expression or whole statements of a function into a new module-level function `NAME` that captures nothing, and calls it in their place; a condition such as `a < b and c < d` needs `--allow-repeated-truth-tests`, which can change behavior where an operand has its own `__bool__`. |

## Experimental refactorings

These might change behavior in cases that nobody has found yet, so they are refused unless you pass `--experimental`.
Review the diff and run the tests after using one.

| Command | Location | What it does |
| --- | --- | --- |
| `move-to-module-level` | cursor on the function | Moves a nested function that captures nothing to module level. |
| `remove-dead-assignment` | cursor on the target | Deletes an assignment to a local that is never read. |
| `inline-variable` | cursor on the variable | Replaces the uses of a variable that is assigned once with its value. |
| `split-variable --new-name NAME` | cursor on the target of `name = value` | Renames that assignment and the reads only it reaches, so a variable assigned twice becomes two. |
| `return-from-each-branch` | cursor on `name` in `return name` | Returns the value from each branch of the `if` before `return name`, instead of assigning `name`. |
| `replace-parameter-with-value` | cursor on the parameter | Drops a parameter that every call passes the same literal, and assigns the literal in the body. |
| `reorder-parameters --parameters NAME... [--allow-evaluation-order-changes]` | cursor on the function | Puts the parameters in the given order (name all of them) and updates every call; `--allow-evaluation-order-changes` also reorders arguments that may depend on each other and cannot be passed by keyword, which can change behavior. |
| `introduce-parameter --new-name NAME [--use-default-value]` | range over an expression in a function | Makes the expression a parameter and passes it at every call; with `--use-default-value`, a literal becomes the default value and no call changes, also for a method. |
| `remove-unused-returned-value [--allow-earlier-release]` | cursor on the value in `return a, b`, or on its variable at a call | Takes a value that no caller reads out of every `return` and every call; one that may be more than a number or a string needs `--allow-earlier-release`, which can change behavior where freeing it does something. |
| `add-override-marker` | cursor on the method, or on the class for all its methods | Puts `@override` directly above a method that certainly overrides one of a base class of the workspace or the standard library, so that a type checker reports it when the base method goes away; it adds the import that the project's other files have, or one from `typing` or `typing_extensions`, where that certainly works, and otherwise shows what to add by hand to one file. |
| `add-type-annotation [--type TYPE] [--type NAME=TYPE...] [--type-import IMPORT...] [--allow-annotation-readers]` | cursor on the function, a parameter, or the target of an assignment | Adds the types you give, with `return=TYPE` for the returned value, or `-> None` without a type; it proves that nothing changes, except for code that finds the function by a computed name and reads its annotations, and not that the types are right, so run the type checker. `--type-import 'from shop import Order'` adds an import that a type needs, under `if TYPE_CHECKING:`, where it never runs; before Python 3.14, quote the type then, as in `--type '"Order"'`. `--allow-annotation-readers` goes on where something may read the types, with a warning at each place: look at them first. |
| `change-type-annotation --type TYPE` or `--type NAME=TYPE... [--type-import IMPORT...] [--allow-annotation-readers]` | cursor on the function, a parameter, or the variable or attribute in the statement with its type | Gives what has a type another one, such as `dict[str, int]` instead of `dict`, with the same checks as `add-type-annotation`, and proves that nothing misses the old type; run the type checker. |
| `unroll-loop` | cursor on `for` | Replaces a small `for` over `range(...)` or a tuple of literals with a copy of its body per value. |
| `simplify-constant-condition` | cursor on `if` or `elif` | Replaces an `if` or `elif` whose condition literals decide, such as `1 == 1` or `False and a`, with the branch that runs; `True and a` becomes `a`. |
| `convert-to-instance-method --receiver NAME` | cursor on the function | Makes a module-level function a method of the class whose `self` every call passes as `NAME`. |
| `make-method-static [--receiver-name NAME]` | cursor on the method, or on a `self.method` call | Makes a method of a closed class a `@staticmethod` taking its receiver as `NAME` (default: the class name in snake_case), and rewrites each `self.m(args)` to `Class.m(self, args)`. |
| `extract-constant --new-name NAME [--all \| --also RANGE...]` | range | Moves a literal to a new module-level constant; `--all` replaces every copy of it in the file. |
| `extract-variable --new-name NAME [--all \| --also RANGE...]` | range on the expression | Assigns an expression to a new local just before its statement and uses the local in its place; `--all` replaces every occurrence in the function: of a literal or a name; of attribute reads such as `item.name` with `--allow-attribute-reads`, when the user vouches that they give the same value throughout; or of any expression with `--allow-fewer-evaluations`, which can change behavior; a condition such as `a < b and c < d` needs `--allow-repeated-truth-tests`, as for `extract-method`. |
| `remove-unused-import` | cursor on the imported name | Deletes an import of a name that nothing uses, when not running it cannot be observed. |
| `introduce-guard-clause` | cursor on `if` | Un-nests an `if` by leaving early with `return`, `continue`, or the jump a branch already ends with or that follows it. |
| `split-and-condition` | cursor on `if` or `elif` | Turns `if a and b:` without `else` into `if a:` with `if b:` inside it. |
| `join-nested-ifs` | cursor on the outer `if` or `elif` | Turns `if a:` whose body is only `if b:`, neither with `else`, into `if a and b:`. |
| `consolidate-duplicate-conditional-fragments` | cursor on `if` | Moves the statement that every branch of an `if` with an `else` ends with to after the `if`. |
| `move-statement-into-branches` | cursor on the statement after an `if` | Moves the statement to the end of each branch of the `if` with an `else` before it, except branches that end with `return`, `raise`, `break`, or `continue`. |
| `chain-exclusive-ifs [--allow-custom-equality]` | cursor on `if` | Turns the `if` and the next `if`, each `name == literal` with different literals, into one `if` / `elif` chain. |
| `collapse-else-if` | cursor on `else`, or on the `if` in it | Turns an `else:` that holds only an `if` into an `elif`. |
| `expand-else-if` | cursor on `elif` | Turns an `elif` into an `else:` that holds an `if`. |
| `introduce-empty-conditional --condition CONDITION [--allow-custom-equality] [--allow-unproven-boolean]` | cursor on the statement | Puts `if CONDITION: pass` with `else: pass` before the statement; the condition tests only locals, such as `kind == "night"` or `name is None`; a flag, such as `verbose` or `self.verbose`, needs `--allow-unproven-boolean`, which can change behavior. |
| `remove-empty-conditional [--allow-custom-equality] [--allow-unproven-boolean] [--allow-fewer-evaluations]` | cursor on `if`, `elif`, or `else` | Deletes the clause and those after it when they hold only `pass`; a condition that may do something, such as `item.quality > 0`, needs `--allow-fewer-evaluations`, which can change behavior. |
| `replace-condition-with-known-value [--allow-custom-equality] [--allow-unproven-boolean]` | range on the condition | Writes `True` or `False` for a condition that an `if` around it already decided. |
| `extract-generator` | range of whole statements | Moves statements that yield into a nested generator, called with `yield from`. |
| `replace-duplicate-function (--keep-at LINE:COLUMN \| --keep-selection-pattern REGEX)` | cursor on the duplicate | Calls the identical function to keep instead, and deletes the duplicate. |
| `move-to-module --target MODULE` | cursor on the function | Moves a module-level function to another module, copying the imports it uses; `--create-target` creates the module, and `--allow-import-changes` allows imports that may run code. |
| `extract-object-from-arguments --parameters NAME,NAME... --type-name NAME [--parameter-name NAME]` | cursor on the function | Groups parameters into a new frozen dataclass and updates the calls. |
| `inline-function [--inline-all] [--new-local-name OLD=NEW]` | cursor on the call's name | Replaces a call of a module-level function with its body; `--inline-all` inlines every call and deletes the `def`. |
| `change-comment --new-text TEXT` | range: exactly one whole comment, or all comment lines below each other in the same column | Replaces the comment, and proves that the program stays the same, but not that the new text is true. `TEXT` has the `#` on each line; `--new-text -` reads it from stdin. To drop some lines, give those that stay. |
| `remove-comment` | range, as for `change-comment` | Deletes the comment and the blank space that it leaves. |

### All occurrences

When the user wants to change an expression or literal everywhere, first extract it with `--all`, then change the one place that is left.
Prefer `--all` to finding the occurrences yourself and giving each with `--also RANGE` or `--also-selection-pattern REGEX`: it misses none, and it refuses when it cannot replace one, or when the value changes between two.
Such a refusal names every obstacle, and its suggestion has options or a command that were tried and succeed; run those instead of editing the rest by hand.
For a value that changes, `extract-iife --all --new-name NAME` makes the expression one function that every occurrence calls.
Give `--also` only when some equal literals or expressions mean something else, and should stay.

```shell
riktig-py extract-constant --experimental --workspace . --file src/order.py --selection-pattern 'price \* (0\.2)' --new-name TAX_RATE --all
```

## The Python version

riktig-py checks a change against one version of Python, and refuses with `python-version-needed` until it knows which.
It knows when the project requires exactly one version, such as `==3.8.*`; `>=3.8` is not enough.
Do what the suggestion of the refusal says: add `--python 3.8` with the lowest version that the project supports.
If the project declares nothing, look for the version that it runs on, such as in `.python-version`, its CI workflows, or its Dockerfile, before you take the one that the suggestion names.
When more refactorings will follow, offer to save it, as `python = "3.8"` in `[tool.riktig]` of `pyproject.toml`, or in a file `riktig.toml` in the root of a project without one; commit it on its own.
If the refusal is `python-not-available`, install that version with the user's consent, and do not pick a later one only because it is installed.
If the project supports several versions, tell the user that the change is not checked on the others, and run the tests on them.

## Locations

```shell
riktig-py rename --workspace . --file src/order.py --at 12:5 --selection-pattern totl --new-name total
riktig-py extract-iife --workspace . --file src/order.py --range 12:5-14:20 --selection-pattern 'total = .*return total'
```

`--workspace` is the root directory of the whole project; a package or a source directory of it is an error that names the directory to give instead.
Lines and columns are 1-based; columns count characters.
The end of a range is just after its last character.
Instead of `--at` or `--range`, the file can hold a marker comment: `# |name` (cursor), `# [text]` (selection), or lines `# [` and `# ]` around whole statements.

Or leave out `--at` and `--range`, and let `--selection-pattern` find the location: put one group around the target, and the pattern must match exactly once in the file.
A cursor is at the start of the group, and a range is the whole group; the refusal is `pattern-not-found` or `pattern-ambiguous` otherwise.
Use specific context, not a greedy `.*`, before the group: it skips to the last place without reporting the others.

```shell
riktig-py rename --workspace . --file src/order.py --selection-pattern 'def total\((count)\)' --new-name amount
```

## Always pass --selection-pattern

It is important to specify accurately the thing to be refactored: serious mistakes have been made by getting this wrong.
A wrong location can still succeed, preserving behavior while changing the wrong code.
Line and column numbers are easy to get wrong.
In `selectionPattern`, give a regex for the code you intend to change: the whole identifier or keyword for a cursor, or the whole selection for a range.
Write it from what you mean to change, not by reading back what is at your line and column, or it checks nothing.
To say which occurrence you mean, include the surrounding code and put a group around the target, as in `var (count) = 0;`.
Prefer to leave out the line and column: with a group around the target, the tool finds it, and refuses unless the regex matches exactly one place in the file.
If you do give the line and column, they point at the target, not at the surrounding code.
Use only one capturing group; write any others as `(?:...)`.
Escape regex characters such as `(`, `.` and `[`.
If the call is refused for a mismatch, correct the line and column or leave them out; do not loosen the regex to something like `.*`.

The regex is Python `re`; `.` also matches line breaks, which are matched as `\n`.
`^` and `$` match at the start and end of each line; `\A` and `\Z` at the start and end of the file.

## Results

By default the command prints a diff and writes nothing; `--apply` writes the files, and `--json` prints the result as JSON.
`--commit-message` also gives the generated commit message (`commit` in the JSON), and `--commit` applies the changes and commits only the edited files with that message; it refuses when an edited file, or another source or build file, already has uncommitted changes.
A message that starts with `! r` instead of `. r` says why behavior may change: check that before relying on the commit.
A `. r` message can still name `visible-outside-workspace`: code outside the workspace may be affected.
The exit code is 0 on success, 1 on a refusal, 2 on an error, and 3 when `--commit` applied the changes but git made no commit.

A refusal has a code, a message, usually a location, and sometimes a suggestion.
Change the selection or the code as it says, then retry.
`riktig-py explain-refusal CODE` says more about a refusal or warning code.
Do not make the same change by hand to get around a refusal without telling the user that it is not verified.
The `--allow-...` options of `rename`, `--allow-annotation-readers`, and `--trust-type-hints`, can change behavior; ask the user before using one.
`--trust-type-hints` believes annotations such as `order: Order`, which most renames of a method or an attribute need.

## MCP

`riktig-py mcp` is an MCP server with the same refactorings as tools: `extract-method` is `extract_method`, and `--new-name` is `newName` and `--python` is `python` in `options`.
`location` takes `file` and `selectionPattern`, and `apply: true` writes the files; without it, the call is a preview.

## Reporting an issue

Report an issue when the output changed behavior or did not compile, when riktig-py crashed, or when a refusal looks wrong or its suggested next step did not help.

1. Cut the case down to a minimal standalone repro, without the user's own code.
2. Run `riktig-py report-issue` and fill in the draft.
3. Show the person the complete text.
4. Only after they approve, file it with `gh issue create --repo RiktigRefactor/RiktigRefactor.Python --title ... --body-file ...`; otherwise give them <https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/new/choose>.

## Commits

Commit refactorings separately from behavior changes.
