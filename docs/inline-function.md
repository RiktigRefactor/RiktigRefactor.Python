# Inline Function

Replaces a call of a module-level function with its body: each argument is assigned to a local named after its parameter, the statements follow, and the returned expression takes the call's place.
The cursor is on the call.
An argument that is already a certainly assigned variable with the parameter's name is used as it is.

- `--inline-all` inlines every call and deletes the `def`; the cursor may be on it.
- `--new-local-name OLD=NEW` (repeatable) renames a local of the function in the caller.

A local can share a caller's variable of the same name only when nothing can see that the inlined code assigns it: the call's statement assigns that variable and reads it nowhere else, or nothing reads it afterwards and it only holds plain values (another object would be freed earlier).
No nested function may use it, and no argument may read it after its parameter was assigned.

## What is accepted

- A plain module-level `def` (not async, decorated, or generic; no `*args` or `**kwargs`), bound once, whose code and defaults nothing replaces.
- A body of statements and one final `return value`.
- A call in a function body that is evaluated first in its statement.

## What is refused

- A body with an early return, a lambda, function, class, or generator expression, `yield`, `await`, `global`, `nonlocal`, or anything that looks at its frame or class (`locals`, `eval`, `super`, `traceback`).
- A local that may be read before it is assigned, or is deleted.
- A call in a `while` condition, `elif`, class body, or on a shared line, with unpacking, or with arguments that do not match; a private name in a class; or a new docstring.
- A call that is a condition, when the function returns `and`, `or`, a chained comparison, or `not` around one: truth would be tested twice.
- A default that is not an immutable literal.
- A local name already used in the caller that cannot be shared.
- A global or builtin in the body that would mean something else at the call.
- The function may not exist yet when the caller runs.
- With `--inline-all`: the function is used other than by calls in its module, is recursive, is in a module with `__all__`, or its `def` evaluates something.
- A `--new-local-name` that is not a plain local or collides.
- Code may use the function or the new locals by spelling.
