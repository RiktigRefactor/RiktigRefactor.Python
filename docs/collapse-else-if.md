# Collapse Else-If

Turns an `else:` that holds only an `if` statement into an `elif`.
The cursor is on the `else`, or on the `if` in it.
[Expand Else-If](expand-else-if.md) is the reverse.
It is the last step of [lifting several conditions](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/recipes.md#the-same-condition-is-tested-again-and-again-in-nested-code).
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/collapse-else-if.md).

## Before

```python
if kind == "night":
    cost = 19
else:
    if kind == "child":
        cost = 0
    else:
        cost = 35
```

## After

```python
if kind == "night":
    cost = 19
elif kind == "child":
    cost = 0
else:
    cost = 35
```

## Why it preserves behavior

To Python, an `elif` *is* an `if` in the `else` branch: both forms have the same syntax tree, and so the same bytecode but for line numbers.
The tool compares the trees of the whole file before and after.

## Layout

The inner `if` with its clauses is dedented to the outer one; lines that begin inside a string keep their text.
A comment after `else:`, and comment lines between it and the `if`, go above the `elif`, and comment lines below the inner `if` that are indented as it is stay with it.
Blank lines between the `else:` and the `if` are removed.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is on something else, such as the `else` of a loop, a `try`, or a conditional expression, or the `else` holds another statement too (`not-an-else-with-an-if`).
- The lines cannot be dedented safely: a form feed is in the indentation, a backslash joins a header to the line before, or tabs and spaces are mixed in different ways (`if-layout-not-supported`).

## Command

```shell
riktig-py collapse-else-if --experimental --workspace . --file src/prices.py --selection-pattern '(else):\n        if kind == "child"'
```
