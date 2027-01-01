# Simplify Constant Condition

Replaces an `if` whose condition literals decide with the branch that runs, or takes literals out of a condition that they do not decide.
The cursor is on the `if` or an `elif`.
It follows [Unroll Loop](unroll-loop.md) and inlining of the loop variable.

- A true `if` leaves its body; a false one leaves its `else` block, turns the first `elif` into `if`, or goes away (leaving `pass` in an empty block).
- A true `elif` becomes `else` and drops the later clauses; a false one goes away.

## What is accepted

A condition of number, string, bytes, and `None` literals (also signed), `not`, `and`, `or`, and comparisons with `==`, `!=`, `<`, `<=`, `>`, `>=` between literals of one kind.
Names (even `__debug__`), calls, tuples, `is`, `in`, and f-strings are refused, and so is comparing bytes with a string or number, which `python -b` reports.

In a condition that is constant only in part, literal operands of `and` and `or` go away: `True and a` becomes `a`, `False and a` means the branch is known, and `a and False and b` becomes `a and False`.
`a and False` is refused, since `a` has to run.
Python 3.5 and 3.6 may test `a` again in `a and True`, so that is refused where testing may have an effect.

## What is refused

- A condition that raises when evaluated, such as `None < None`.
- Removing code changes how the rest compiles: it makes a name local, global, or nonlocal; has the only `yield`, or zero-argument `super()` or `__class__` of a class; or is an annotated assignment in a module or class body.
- A string would become a docstring.
- A block starts on its header's line, or is not indented more than the statement.
