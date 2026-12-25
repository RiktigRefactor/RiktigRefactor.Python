# Return from Each Branch

Replaces `name = value` at the end of each branch of an `if` statement with `return value`, when the statement right after the `if` is `return name`, and deletes that `return`.
The cursor can be on the name in `return name` or on the target of one of the last assignments.
See the [specification](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/return-from-each-branch.md).

## Before

```python
def score(self):
    result = ""
    if self.player1_points == self.player2_points:
        result = tie_score(self)
    elif self.player1_points >= 4 or self.player2_points >= 4:
        result = endgame_score(self)
    else:
        result = running_score(self, result)
    return result
```

## After

```python
def score(self):
    result = ""
    if self.player1_points == self.player2_points:
        return tie_score(self)
    elif self.player1_points >= 4 or self.player2_points >= 4:
        return endgame_score(self)
    else:
        return running_score(self, result)
```

A branch may also end with another `if` statement, whose branches then count as branches, or with `return` or `raise`, which stays as it is.
Earlier assignments, such as `result = ""`, stay; [Inline Variable](inline-variable.md) or [Remove Dead Assignment](remove-dead-assignment.md) can remove them next.
A `yield` value is parenthesized: `return (yield x)`.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The variable is not a local of the function, the statement after the `if` is not `return name`, or the cursor is on an assignment that is not the last statement of a branch (`not-returned-after-if`).
- A branch does not end with `name = value` (a single plain target: not `+=`, an annotation, or `a = b = value`), `return`, `raise`, or another `if` statement; an `if` statement has no `else`; or no branch assigns the variable (`branch-does-not-assign`).
- A nested function, lambda, class, or comprehension uses the variable, so it could see the value after the return (`variable-used-in-nested-scope`).
- The `if` statement is inside a `try` or `with` statement, whose finally clause or `__exit__` runs after the return (`return-inside-try-or-with`).
- The `return name` line shares its line with another statement.
- Code may use the variable by its spelling, such as `locals()` or a tracer that reads `frame.f_locals`.

## Command

```shell
riktig-py return-from-each-branch --experimental --workspace . --file src/tennis.py --at 12:12 --selection-pattern 'return (result)'
```
