# Remove Unused Returned Value

When a function returns several values and no caller reads one of them, takes it out of every `return`, every call, and a `tuple[...]` return annotation.
The cursor is on the value in a `return`, or on the variable that receives it in a caller.
The value is still computed; [Remove Dead Assignment](remove-dead-assignment.md) can delete that.

## What is refused

- A function that is a generator or async, or whose `return`s do not all write out the same number of values.
  Its end may be reached only with three values or more.
- A value that is not a literal or a certainly assigned local; [Extract Variable](extract-variable.md) can name it first.
- A call that is not the whole right side of an assignment to that many targets, or a statement by itself; or a receiving variable that is read, deleted, declared, global, or an attribute.
- Calls that cannot all be found: a method, decorated, used as a value, reachable by spelling, named in a string, or with a name that has a role; or code may read the variable by its spelling.
- With three values or more, parentheses or a line continuation next to the value.

A caller outside the workspace gives the warning `visible-outside-workspace`.

## The end of the value

The value is now freed when the function returns, not when the caller ends, which matters for something like a `TemporaryDirectory`.
So it must certainly be plain: every assignment to it is a number, string, `None`, an `is` or `in` comparison, or a tuple of or operation on these.
The same holds for what the caller's variable held before, which the assignment freed.
`--allow-earlier-release` accepts other values, with the warning `earlier-release`.

## Inside `with`

A manager that suppresses an exception would end the function without a `return`.
So a `return` of two values is inside `with` only where each manager certainly lets exceptions through: `open` and standard library managers known to; an object of a workspace class without bases whose `__exit__` returns nothing, `None` or `False`; a `@contextlib.contextmanager` whose `yield` is in no `try` with `except` and no suppressing `with`; or a variable or attribute only ever assigned one of these.
Not seen is code outside the class that replaces such an attribute under a name computed at run time, as in `setattr(owner, "_lo" + "ck", other)`, which is a [limitation](limitations.md#what-a-program-can-observe-about-itself) of every refactoring.
A manager that gets its `__exit__` from an argument, such as `threading.Condition(lock)`, is refused.
