# Consolidate duplicate conditional fragments

When every branch of an `if`/`elif`/`else` chain ends with the same statement, removes it from each branch and puts one copy right after the `if`.
The cursor is on the `if` keyword (not an `elif`).
[Move statement into branches](move-statement-into-branches.md) is the opposite.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/consolidate-duplicate-conditional-fragments.md).

## Before

```python
def fill_cost(res, kind, age):
    if kind == "night":
        cost = 0
        res["cost"] = cost
    elif age < 15:
        cost = 25 + age
        res["cost"] = cost
    else:
        cost = 35
        res["cost"] = cost
```

## After

```python
def fill_cost(res, kind, age):
    if kind == "night":
        cost = 0
    elif age < 15:
        cost = 25 + age
    else:
        cost = 35
    res["cost"] = cost
```

Now the `if` only assigns `cost`, so Extract IIFE of it gives a function that returns the cost, and Return from each branch then returns it from each branch (the `lift-pass-cost` kata in `tests/katas/`).

## Why it preserves behavior

Exactly one branch runs, because there is an `else`.
When it reaches its last statement, running that statement and then leaving the `if` is the same as leaving the `if` and running it next: leaving a branch evaluates nothing.
When the branch leaves earlier (`return`, `raise`, `break`, `continue`, or an exception), the statement does not run either way, since the `if` is left the same way.
The statement stays in the same block, so the same `try`, `with`, and loop statements surround it.
The copies are the same statement: the same syntax tree, with each name binding to the same symbol (a comprehension or lambda in each copy has its own scope, and those scopes correspond).

If every branch ends with the same `return`, `raise`, `break`, or `continue`, it moves too.

A branch left with no statements gets `pass`.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on the `if` of an `if` statement, for example on `elif` or on a `match` statement (`not-an-if-statement`).
  `match` statements are not supported: a `match` without a case that always matches can run no case.
- The chain has no `else` (`if-has-no-else`): the statement would also run when no branch runs.
- The branches do not all end with the same statement, or names in them bind to different symbols (`branches-end-differently`).
- The copies differ in more than their indentation, such as a comment or spacing that keeping one copy would lose (`duplicates-differ-in-text`).
- The statement has a `global` or `nonlocal` declaration, or is an annotated assignment outside a function (`statement-not-movable`).
- A copy shares a line with the `if` header, `else:`, or another statement, or a branch is not indented more than the `if` (`if-layout-not-supported`).
- Re-indenting the statement would change it, such as an expression inside a template string that continues onto another line (`if-layout-not-supported`).

Only trailing duplicates are moved.
A statement that every branch starts with would run before the condition instead of after it, which needs the condition and the statement to be independent; that is not done.

## Layout

The remaining copy is re-indented to the `if`'s indentation, except lines inside a multi-line string.
Comments on lines of their own after the last statement of the `else` branch stay where they are, after the moved statement.

## Command

```shell
riktig-py consolidate-duplicate-conditional-fragments --workspace . --file src/prices.py --at 2:5
```
