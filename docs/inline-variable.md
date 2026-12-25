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

The value gets parentheses, except where it plainly needs none: a name, a constant, an attribute, a call, an index or a display, and any other value on one line that becomes a whole index, the only argument of a call, or the whole condition of an `if` or `while`.
A value right next to a keyword, as in `limit()in codes`, keeps them too.
Parentheses around the use stay.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The variable is not bound exactly once, by `name = value` (`not-assigned-once`).
- The value is not a constant (or a tuple of constants), or a parameter that is never rebound or deleted, with every use in the same scope.
  Any value is allowed when the only use is all of `return name`, or the value of an assignment to plain names, in the very next statement.
  Any value is also allowed when the only use is in the very next statement and [Extract Variable](extract-variable.md) would accept the value in its new place and give the original program back: that proves that evaluating it a little later changes nothing.
- A use is not in a later statement of the assignment's block, is inside an f-string or template string, is a statement of its own, or is what a `with` statement enters and the value is a tuple.
- The assignment shares its line, or removing it would turn the next string into a docstring.
- Code may use the variable by its spelling.

## Command

```shell
riktig-py inline-variable --experimental --workspace . --file src/tennis.py --at 12:5
```
