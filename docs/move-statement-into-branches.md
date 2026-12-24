# Move Statement into Branches

Moves the statement right after an `if`/`elif`/`else` chain to the end of each branch.
The cursor is on the statement (the innermost statement that holds the cursor must come right after the `if` in the same block).
[Consolidate Duplicate Conditional Fragments](consolidate-duplicate-conditional-fragments.md) is the opposite.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-statement-into-branches.md).

## Before

```python
def fill_cost(res, kind):
    if kind == "night":
        cost = 0
    elif kind == "closed":
        return None
    else:
        cost = 35
    res["cost"] = cost
    return res
```

## After

```python
def fill_cost(res, kind):
    if kind == "night":
        cost = 0
        res["cost"] = cost
    elif kind == "closed":
        return None
    else:
        cost = 35
        res["cost"] = cost
    return res
```

It is useful before changing one branch on its own; Return from Each Branch is a special case of it followed by inlining.

## Why it preserves behavior

The statement after the `if` runs exactly when the branch that ran completes normally.
With an `else`, some branch always runs, and a copy at the end of it runs exactly when that branch completes normally.
A branch whose last statement is `return`, `raise`, `break`, or `continue` never completes normally, so it gets no copy (it would be unreachable).
The copies stay in the same block as the `if`, so the same `try`, `with`, and loop statements surround them, and their names bind to the same symbols as the statement's.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The innermost statement at the cursor does not come right after an `if` statement in its block, for example after a `for` or `match` statement (`not-after-an-if`).
- The `if` chain has no `else` (`if-has-no-else`): the statement also runs when no branch runs.
- Every branch ends with `return`, `raise`, `break`, or `continue`, so the statement never runs (`no-branch-reaches-the-statement`).
- The statement has a `global` or `nonlocal` declaration, or is an annotated assignment outside a function (`statement-not-movable`).
- A later branch declares `global` or `nonlocal` a name that the statement uses, so an earlier copy would come before the declaration (`statement-not-movable`).
- The layout does not let the statement move (`if-layout-not-supported`):
  - the statement, or the last statement of any branch, shares a line with another statement;
  - a branch, even one that would get no copy, is on the line of its header;
  - a branch is not indented more than the `if`, or tabs and spaces are mixed in different ways, or a form feed is in the indentation;
  - a line that ends with a backslash comes right before the `if`, the first or last statement of a branch, or the statement;
  - the statement has a template string, or an f-string `=` field, with an expression that spans lines: these record the source text of the expression, with its line breaks.

## Layout

Each copy is indented like its branch, except lines inside a multi-line string, and goes right after the branch's last statement, before comment lines that follow it.
A comment on the statement's own lines is copied; comment lines between the `if` and the statement stay where they are.

## Command

```shell
riktig-py move-statement-into-branches --workspace . --file src/prices.py --at 8:5
```
