# Extract Generator

Moves whole statements that `yield` into a nested generator function, and replaces them with `yield from`.
The specification has no page for this refactoring yet.

## Before

```python
def report(rows):
    yield "name"
    for row in rows:
        yield row.name
```

## After

```python
def report(rows):
    yield "name"

    def _extracted1(rows):
        for row in rows:
            yield row.name

    yield from _extracted1(rows)
```

Variables are passed and returned as by [Extract Non-capturing Lambda / IIFE](extract-iife.md), whose other refusals also apply; a returned value is the result of `yield from`.
`yield from` passes `send`, `throw`, and `close` on to the new generator.

## What is also refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The selection is not whole statements of a function defined with `def`, or does not yield.
- The selection contains a `return` of the function, also at the end of the function, where Extract Non-capturing Lambda / IIFE accepts it.
- The selection is inside a `try` or `with`, which could see `StopIteration` turned into `RuntimeError` in a different place, or lost assignments.
- The selection uses a variable of an enclosing function, which could be assigned while the generator is suspended.
- A `with`, or an `except` that is not limited to builtin subclasses of `Exception`, surrounds a selected `yield`: it could swallow `GeneratorExit`, after which `yield from` raises it again.
- A `finally` clause around a selected `yield` that a `break`, `continue`, or `return` can leave, or that yields itself, for the same reason.

## Command

```shell
riktig-py extract-generator --experimental --workspace . --file src/report.py --range 3:5-4:23
```
