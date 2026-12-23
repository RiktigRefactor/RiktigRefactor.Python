# Introduce Guard Clause

Replaces a nested conditional with a guard clause.
The specification has no page for this refactoring yet.

## The forms

An `if` without `else` that is the last statement of a function body or loop body is inverted and leaves early:

```python
for order in orders:
    if order.paid:
        ship(order)
```

becomes

```python
for order in orders:
    if not order.paid:
        continue
    ship(order)
```

In a function body the guard is `return`.
The `if` may also be last in a `with` block (or nested `with` blocks) that is itself last in the function or loop body:
leaving the block by `return` or `continue` calls `__exit__` with no exception, just as reaching its end does.
Other blocks, such as `try` with its `else`, are not looked through.

An `if` without `else` that is followed, in the same block, by `return`, `raise`, `break`, or `continue` gets a copy of that statement as its guard:

```python
if order.paid:
    ship(order)
return total
```

becomes

```python
if not order.paid:
    return total
ship(order)
return total
```

The original statement stays where it is, so both paths do what they did before, whatever block the `if` is in: a `break` leaves the same loop (and skips the same loop `else`), and a `raise` or `return` meets the same `try` and `with` statements.
The copy leaves out the comments around the statement.
The `if` body must not already end with such a statement.
The copy is a second source location, which code that identifies its caller by line can see: a warning raised by the copied statement is shown once for each of the two lines.

When the `if` branch ends with `return`, `raise`, `break`, or `continue`, the `else` is removed (an `elif` becomes `if`).
When only the `else` branch ends that way, the condition is negated and the branches are swapped.

The condition is negated with `not`, or by removing a `not`; comparisons are not inverted, since `not a < b` need not equal `a >= b`.

## Comments

A comment ending the `if` line stays on the `if` line, even when the condition is negated.
A comment ending the `else:` line becomes a line of its own at the start of what was the `else` block.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.
No form applies, a condition that must be negated has a comment inside it, code follows the colon of the header or `else`, or a block starts on its header's line.

With Python 3.5 and 3.6 only, a form that negates the condition is refused when the condition has `and` or `or` whose operands could be tested twice (`truth-test-count-changes`).
These versions make a value of `a and b` in `not (a and b)` and test it again, which a `__bool__` with an effect sees.
Operands that are a `not`, `is`, `in`, or a constant can be tested twice without effect; the last operand can be any expression that is not itself such a condition (see [Split And-Condition](split-and-condition.md#why-it-preserves-behavior)).

## Command

```shell
riktig-py introduce-guard-clause --experimental --workspace . --file src/order.py --at 12:5
```
