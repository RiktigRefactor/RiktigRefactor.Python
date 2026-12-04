# Remove dead assignment

Deletes an assignment `name = value` to a local variable of a function that is never read, when evaluating the value does nothing.
The specification has no page for this refactoring yet.

## Before

```python
def score(game):
    points = 0
    return game.score
```

## After

```python
def score(game):
    return game.score
```

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on the single target of `name = value` in a function, the assignment shares its line, or removing it would turn the next string into a docstring.
- The variable is read, deleted, augmented, or declared `nonlocal` anywhere, even before the assignment or after another one.
- The value is not a constant, a parameter that is never deleted, or a list, tuple, set, or dictionary of such values (set elements and dictionary keys are constants).
- Code may use the variable by its spelling.

An object that the variable held before can now be released later.

## Command

```shell
riktig-py remove-dead-assignment --experimental --workspace . --file src/tennis.py --at 12:5
```
