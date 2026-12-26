# Expand Else-If

Turns an `elif` into an `else:` that holds an `if` statement, which makes a place for a statement before that `if`.
The cursor is on the `elif`.
[Collapse Else-If](collapse-else-if.md) is the reverse, and says [why both preserve behavior](collapse-else-if.md#why-it-preserves-behavior).
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/collapse-else-if.md#expand-else-if).

## Before

```python
if kind == "night":
    cost = 19
elif kind == "child":
    cost = 0
else:
    cost = 35
```

## After

```python
if kind == "night":
    cost = 19
else:
    if kind == "child":
        cost = 0
    else:
        cost = 35
```

## Layout

The clause and those after it are indented by one more step, which is what the body of the clause is indented more than its header, or four spaces where every body is on the line of its header.
Lines that begin inside a string keep their text.
Comments above the clause stay above the `else:`.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes: the cursor is not on an `elif` (`not-an-elif`), or the lines cannot be indented safely (`if-layout-not-supported`).

## Command

```shell
riktig-py expand-else-if --experimental --workspace . --file src/prices.py --selection-pattern '(elif) kind == "child"'
```
