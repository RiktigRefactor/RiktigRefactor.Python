# Replace Condition with Known Value

Writes `True` or `False` in place of a condition that an `if` around it already decided.
The selection is the whole condition, or one operand of its `and`, `or`, or `not`.
[Simplify Constant Condition](simplify-constant-condition.md) can then remove the code that never runs.

## What is known

- In the body of an `if` or `elif`, its condition is true; in the clauses after it, false.
- A true `a and b` makes both true, a false `a or b` both false, and `not` turns it around.
- `!=` is the opposite of `==`, and `is not` of `is`.
- When `name == "a"` is true, `name == "b"` is false (also for `is`); a false one says nothing about `"b"`.
- An `and` with an operand known to be false is false, whatever follows.

## Why it preserves behavior

The variable is a local that nothing binds between the outer test and the repeat.
The tests, [those of Introduce Empty Conditional](introduce-empty-conditional.md#what-is-accepted), run no code and give the same answer for the same object, with the same two `--allow-...` options.
For `self.verbose` under `--allow-unproven-boolean`, nothing in between may assign an attribute `verbose`; where other code may run in between, no code of the workspace may, except `self.verbose = ...` in an `__init__`, or declare `global verbose`.
Assignments by spelling, such as `setattr`, are not found.

## What is refused

- Nothing decides the condition, or it has another kind of test.
- The variable is not a local of the function, or may be bound or deleted in between, counting all of an enclosing loop inside the branch, and the statement that holds the selection.
- The value of the condition is used, not only its truth.
- A dropped operand assigns, yields, or has a scope of its own.
