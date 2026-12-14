# Inline Variable

Replaces each use of a local variable of a function that is assigned once with its value, and deletes the assignment.
The cursor can be on the assignment or on a use.
The specification has no page for this refactoring yet.

## Before

```python
def score(game):
    result = ""
    return describe(game, result)
```

## After

```python
def score(game):
    return describe(game, "")
```

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The variable is not bound exactly once, by `name = value` (`not-assigned-once`).
- The value is not a constant (or a tuple of constants), or a parameter that is never rebound or deleted, with every use in the same scope.
  Any value is allowed when the only use is all of `return name`, or the value of an assignment to plain names, in the very next statement.
- A use is not in a later statement of the assignment's block, or is inside an f-string or template string.
- With the value in its place, a use would be part of an expression that CPython computes once when it compiles and shares, such as `(1000, 2)` for `(first, 2)`, where each run built a new object.
- The assignment shares its line, or removing it would turn the next string into a docstring.
- Code may use the variable by its spelling.

## Command

```shell
riktig-py inline-variable --experimental --workspace . --file src/tennis.py --at 12:5
```
