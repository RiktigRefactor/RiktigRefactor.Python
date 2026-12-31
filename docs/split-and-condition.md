# Split And-Condition

Turns `if a and b:` into `if a:` with `if b:` inside it, splitting at the first `and`.
The cursor is on the `if` or `elif`.
[Join Nested Ifs](join-nested-ifs.md) is the reverse.
`b` now has a statement boundary before it, so a later Extract Variable can name it without changing when it is evaluated.

## Why it preserves behavior

Both forms evaluate `a`, evaluate `b` only when `a` is true, and run the body only when both are true.
The Language Reference suggests that a false `a` is tested twice in `a and b`, but CPython jumps, and tests each operand at most once, and releases it right after, in both forms.
This was checked on CPython 3.7 to 3.15, and test cases such as [truth-tested-once-per-operand](../tests/cases/split-and-condition/success/truth-tested-once-per-operand/) fail if it changes.
Other Python implementations are not checked.

Python 3.5 and 3.6 may test the value of `a and b` again.
There only operands for which a second test has no effect are accepted: `not`, `is`, `in`, a constant, or `and` and `or` of these; the last operand can be any expression except a chained comparison, a conditional expression, or another `and` or `or`.

## Layout

Operands keep their text; one that spans lines is parenthesized.
A comment around the `and` is dropped.
The new syntax tree must be the old one with only the `if` replaced.

## What is refused

The condition is not an `and`; the `if` has an `else` or `elif` (an `elif` with none after it splits); or the body cannot be re-indented safely: its indentation does not extend the header's, has a form feed or mixed tabs and spaces, or a backslash precedes the `if` or a statement of the body.
