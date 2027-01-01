# Introduce Guard Clause

Replaces a nested conditional with a guard clause, in one of these forms:

- An `if` without `else` that is last in a function or loop body is inverted and leaves early, by `return` or `continue`.
  It may also be last in `with` blocks that are last there, since leaving them early calls `__exit__` as reaching the end does.
- An `if` without `else` that is followed by `return`, `raise`, `break`, or `continue` gets a copy of that statement as its guard, without its comments; the original stays.
  The copy is a second source line, so a warning that it raises is shown once for each line.
- When the `if` branch ends with one of those, the `else` is removed.
  When only the `else` branch does, the condition is negated and the branches are swapped.

The condition is negated with `not`, or by removing a `not`; comparisons are not inverted, since `not a < b` need not equal `a >= b`.
A comment ending the `if` line stays there, and one ending the `else:` line moves into what was the `else` block.

It is refused when no form applies, code follows the colon of a header, or a block starts on its header's line.
With Python 3.5 and 3.6, negating a condition with `and` or `or` is refused when [an operand could be tested twice](split-and-condition.md#why-it-preserves-behavior).
