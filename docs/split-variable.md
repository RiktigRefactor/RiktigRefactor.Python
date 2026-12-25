# Split Variable

(Fowler: *Split Variable*, also called *Split Temporary Variable*.)

Gives one assignment `name = value` of a function's local variable, and the reads that only that assignment reaches, a new name (`newName`).
Each part of a variable that is assigned more than once can then be read, renamed, or inlined on its own.
The specification's page is `refactorings/split-variable.md`.

## Before

```python
def score(first, second):
    player_number = 1
    if player_number == 1:
        result = first
    player_number = 2
    if player_number == 1:
        result = second
    return result
```

## After

Split Variable at the second `player_number`, with `newName` `second_player`:

```python
def score(first, second):
    player_number = 1
    if player_number == 1:
        result = first
    second_player = 2
    if second_player == 1:
        result = second
    return result
```

Each variable is now assigned once, so Inline Variable can inline both.

## Which reads are renamed

The reads after the assignment in its block (including those in nested `if`, `for`, `while`, `try`, `with`, and `match` statements there), up to the next `name = value` in the same block, and the reads in that next assignment's value.
Reads in the assignment's own value read the earlier value and keep the old name.

The tool renames them only when it can prove that the assignment is the only one that reaches them, and that the assigned value reaches no other read:

- The assignment is not in the body of a loop, so its value cannot come back to earlier statements on the next iteration.
- Between the assignment and the next `name = value` in the block, the variable is only read: not assigned another way (in a nested statement, by `+=`, `for`, `with ... as`, `except ... as`, `:=`, `import`, `def`, or a match pattern) and not deleted.
- Without a next assignment in the block, no read comes after the block, where the value could flow, unless the block ends with `return` or `raise`, or with an `if` statement whose every branch does.
- With a next assignment, or a block that leaves the function, a later read is allowed only when no `try` or `with` statement around the assignment could catch an exception before that.
- No nested function, lambda, class, or comprehension uses the variable, since it could run at any time.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on the target of `name = value` of a function's local (`not-a-simple-assignment`): augmented, annotated, chained, and tuple assignments, module and class variables, and names declared `global` or `nonlocal`.
- `newName` is not an identifier, is a keyword, is not NFKC-normalized, or starts with two underscores (`invalid-identifier`), or the function or code nested in it already uses it (`name-already-used`).
- The assignment is in the body of a loop (`assignment-in-loop`).
- A nested scope uses the variable (`variable-used-in-nested-scope`).
- The variable is assigned another way or deleted before the next assignment (`variable-changed-before-next-assignment`).
  A generator expression that is created before the next assignment and assigns it with `:=` counts, as in `later = (n := x for x in items)`: `next(later)` assigns `n` at any time.
- The value might reach a read that would keep the old name (`value-may-reach-other-uses`).
- The assignment is the variable's only binding and the variable has other uses, which would then find a global or builtin (`variable-would-stop-being-local`).
- A renamed read is in an f-string `=` field or a template string, which show its source text (`string-names-symbol`).
- The variable is the first parameter of a function that uses `super` or `__class__`, as zero-argument `super()` reads it, also in a comprehension or under another name (`super-or-class-cell`).
- Code may use the variable by its spelling, such as `locals()` (`dynamic-access-possible`).

## Command

```shell
riktig-py split-variable --experimental --workspace . --file src/tennis.py --at 12:9 --new-name second_player
```
