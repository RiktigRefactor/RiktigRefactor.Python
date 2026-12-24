# Split And-Condition

Turns an `if` whose condition is an `and` into two nested `if` statements, splitting at the first `and`.
The cursor is on the `if` (or `elif`) keyword.
[Join Nested Ifs](join-nested-ifs.md) is the reverse.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/split-and-condition.md).

## Before

```python
if "age" in request.args and request.args.get("age", type=int) < 6:
    return 0
```

## After

```python
if "age" in request.args:
    if request.args.get("age", type=int) < 6:
        return 0
```

The second operand now has a statement boundary before it, so a later refactoring, such as Extract Variable, can move it into a statement of its own inside the outer `if` without changing when it is evaluated.

`a and b and c` becomes `if a:` with `if b and c:` inside it; split again to go further.
An `elif` with no `else` after it splits the same way: `elif a and b:` becomes `elif a:` with `if b:` inside it.

## Why it preserves behavior

Both forms evaluate `a`, evaluate `b` only when `a` is true, and run the body only when both are true.

The Language Reference describes `a and b` as returning `a` when `a` is false, and the `if` statement as then testing the truth of that result, which would test the truth of a false `a` twice, while the nested form tests it once.
CPython does not do that: it compiles a boolean operator in a condition to conditional jumps and tests the truth of each operand at most once, in `if`, `elif`, and `while` conditions, at module level, in classes, and in functions.
This was checked with a `__bool__` that counts its calls, on CPython 3.7 to 3.15, for operands that are `or`, `and`, `not`, `:=`, a conditional expression, and a comparison, and with `__len__` instead of `__bool__`.
Each operand's value is also released right after its truth is tested, in both forms, so a `__del__` runs at the same point.
The test cases [truth-tested-once-per-operand](../tests/cases/split-and-condition/success/truth-tested-once-per-operand/) and [truth-by-len-and-release-of-each-operand](../tests/cases/split-and-condition/success/truth-by-len-and-release-of-each-operand/) fail if a CPython version stops doing this.
Other Python implementations are not checked.

Python 3.5 and 3.6 make a value of `a and b` and test it again, unless an optimization of the bytecode applies, which depends on how long the code is.
There both refactorings accept only operands for which a second test has no effect: `not`, `is`, `in`, a constant, or `and` and `or` of these; the last operand can be any expression except a chained comparison, a conditional expression, or `and` or `or` of other operands.

## Layout

Each operand keeps its text, with its parentheses, and an operand that spans lines is put in parentheses.
Parentheses around the whole condition are dropped.
A comment inside an operand stays with it, and one around the `and` is dropped.
A comment ending the `if` line ends the inner `if` line, right before the body as before.
The body is indented one more step, the step by which the body was indented; lines that begin inside a string keep their text.
Comment lines below the body that are indented as it is go with it.
A body on the `if` line stays on the inner `if` line: `if a and b: x` becomes `if a:` with `if b: x` inside it.

The new syntax tree must be the old one with only the `if` replaced by the nested ifs, or the refactoring refuses.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.
With Python 3.5 and 3.6, an operand that may be tested twice is refused too (`truth-test-count-changes`), as described above.
The condition is not an `and` (`not-an-and-condition`); the `if` has an `else` or `elif`, which both ifs would need (`if-has-else`); or the body cannot be re-indented safely (`if-layout-not-supported`):

- its indentation does not extend the header's, has a form feed, or mixes tabs and spaces in different ways;
- a line that ends with a backslash comes right before the `if` or a statement of the body, whose indentation is then that of the line above;
- it has a template string, or an f-string `=` field, with an expression that spans lines: these record the source text of the expression, with its line breaks.

## Command

```shell
riktig-py split-and-condition --workspace . --file src/prices.py --at 12:5
```
