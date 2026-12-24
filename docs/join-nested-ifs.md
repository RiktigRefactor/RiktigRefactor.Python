# Join Nested Ifs

Turns an `if` whose body is only another `if` into one `if` whose condition is an `and`.
The cursor is on the outer `if` (or `elif`) keyword.
[Split And-Condition](split-and-condition.md) is the reverse.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/join-nested-ifs.md).

## Before

```python
if count := len(items):
    if count > 2 if strict else count > 1:
        return count
```

## After

```python
if (count := len(items)) and (count > 2 if strict else count > 1):
    return count
```

An operand is put in parentheses when `and` would otherwise take it apart: `or`, a conditional expression, a lambda, `:=`, and `yield`; and when it spans lines.
An operand that is itself an `and` is not: `if a and b:` around `if c and d:` becomes `if a and b and c and d:`, which evaluates and tests the same operands in the same order.
The new syntax tree must be the old one with only the outer `if` replaced, its condition being the `and` of the operands of both conditions, or the refactoring refuses.

Neither `if` may have an `else` or `elif`, and the outer body must be only the inner `if`.
An outer `elif` with no `else` after it joins the same way.

## Why it preserves behavior

See [Split And-Condition](split-and-condition.md#why-it-preserves-behavior): each operand is evaluated, and its truth tested, at most once, in the same order, in both forms.

With Python 3.5 and 3.6, an operand that may be tested twice is refused (`truth-test-count-changes`), as described there.

## Layout

The joined header is on the outer header's line, with the inner header's ending comment.
The inner body is indented as the inner `if` was indented, less the outer `if`'s indentation; lines that begin inside a string keep their text.
Comment lines below the inner body that are indented as it is go with it.
A body on the inner `if` line stays on the joined line.
Blank lines between the two headers are removed.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.
The outer body is not only an `if` (`not-nested-ifs`); either `if` has an `else` or `elif` (`if-has-else`); a comment is in or after the outer header, between the headers, in the inner condition, or after the inner `if` in the body of the outer one (`comment-would-be-lost`); a backslash is between the headers, or the body cannot be re-indented safely, for the same reasons as in [Split And-Condition](split-and-condition.md#what-is-refused) (`if-layout-not-supported`).

## Command

```shell
riktig-py join-nested-ifs --workspace . --file src/prices.py --at 12:5
```
