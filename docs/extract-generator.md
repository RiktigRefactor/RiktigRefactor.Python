# Extract Generator

Moves whole statements of a `def` that `yield` into a nested generator function, and replaces them with `yield from`.
Variables are passed and returned as by [Extract Non-capturing Lambda / IIFE](extract-iife.md), whose other refusals also apply.
`yield from` passes `send`, `throw`, and `close` on to the new generator.

It is also refused when:

- The selection contains a `return`, even at the end of the function.
- The selection is inside a `try` or `with`, which could see `StopIteration` turned into `RuntimeError` in a different place, or lost assignments.
- It uses a variable of an enclosing function, which could be assigned while the generator is suspended.
- A `with`, or an `except` that is not limited to builtin subclasses of `Exception`, surrounds a selected `yield`: it could swallow `GeneratorExit`, after which `yield from` raises it again.
- For the same reason, a `finally` around a selected `yield` yields itself, or can be left by `break`, `continue`, or `return`.
