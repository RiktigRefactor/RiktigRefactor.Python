# Unroll loop

Replaces a small `for` loop over literal values with one copy of its body per value, each after an assignment of that value to the loop variable.
The cursor is on the loop's header, such as on `for`.
It only unrolls: an `if` that the values make constant stays as it is, for [Simplify constant condition](simplify-constant-condition.md) once the loop variable is inlined.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/unroll-loop.md).

## Before

```python
def running_score(self, result):
    for player_number in range(1, 3):
        if player_number == 1:
            points = self.player1_points
        else:
            result += "-"
            points = self.player2_points
        result += NAMES[points]
    return result
```

## After

```python
def running_score(self, result):
    player_number = 1
    if player_number == 1:
        points = self.player1_points
    else:
        result += "-"
        points = self.player2_points
    result += NAMES[points]
    player_number = 2
    if player_number == 1:
        points = self.player1_points
    else:
        result += "-"
        points = self.player2_points
    result += NAMES[points]
    return result
```

The loop variable is assigned, not substituted: it still exists after the loop with its last value, the body may change it, and functions made in the body still see one variable.
An `else` clause always runs after the last iteration of a loop without `break`, so its body follows the last copy.

## What is accepted

- A `for` statement (not `async for`) whose target is a single name.
- The iterable is the builtin `range` called with 1 to 3 int literals (a sign is allowed), with values from -5 to 256, or a tuple or list display of literals (numbers, strings, bytes, `True`, `False`, `None`, `...`, and tuples of them).
- It runs 1 to 10 times.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on the header of a `for` statement (`not-a-for-loop`).
- The iterable is anything else, `range` has a step of 0, or a value of `range` is outside -5 to 256 (`loop-iterable-not-literal`).
  CPython shares one object for each int in that range, so `is` sees the same objects whether a value comes from `range` or from a literal.
- `range` might not be the builtin: the program binds it, the loop is in a class body (whose namespace a metaclass can fill), the module has a star import, a submodule of the package is named `range`, code may set the module's globals by spelling, the workspace uses the `builtins` module or `__builtins__`, a string may name `range` on builtins or a module (such as `"builtins.range"`, which `mock.patch` takes), or code sets a name that it computes (`loop-iterable-not-literal` or `dynamic-access-possible`).
- It runs no times or more than 10 times (`loop-iteration-count`).
- The target is not a single name, such as `for a, b in ...` (`loop-target-not-a-name`).
- A `break` or `continue` belongs to this loop, including one in the `else` clause of a loop inside the body (`loop-break-or-continue`).
- The loop has a `global` or `nonlocal` declaration, or, outside a function, an annotated assignment (`loop-body-not-supported`).
- The layout: the loop shares a line, the header or the `else:` line has a comment or is not alone on one line, the body starts on the header's line, or the body's indentation does not extend the loop's (`loop-layout-not-supported`).

## Command

```shell
riktig-py unroll-loop --experimental --workspace . --file src/tennis.py --at 24:5 --selection-pattern '(for) player_number in range\(1, 3\)'
```
