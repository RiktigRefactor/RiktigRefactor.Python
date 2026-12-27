# Remove Unused Returned Value

When a function returns several values and no caller reads one of them, takes it out of every `return` and out of every call.
The cursor is on the value, in a `return` of the function, or on the variable that receives it, in a caller.
[Extract Method](extract-method.md) leaves such values where it cannot prove that a variable may be let go of early.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/remove-unused-returned-value.md).

## Before

```python
def endgame(first, second):
    lead = "ahead" if first > second else "behind"
    result = "Win, " + lead
    return lead, result


def score(first, second):
    lead, result = endgame(first, second)
    return result
```

## After

```python
def endgame(first, second):
    lead = "ahead" if first > second else "behind"
    result = "Win, " + lead
    return result


def score(first, second):
    result = endgame(first, second)
    return result
```

With three values or more, the others stay a tuple.
The value is still computed; [Remove Dead Assignment](remove-dead-assignment.md) can delete that when it does nothing.
A return annotation `tuple[str, str]` or `Tuple[str, str]` loses the type too.

## Why it preserves behavior

Every call of the function is known, and none of them reads the variable, so nobody needs the value.
What the `return` no longer mentions is a literal or a variable that is certainly assigned, so not reading it cannot be seen.
Every `return` writes out the same number of values and the function cannot end without one, so each caller took apart a tuple of that length, and still does with one value less.
Of three values or more, the function may also end without a `return`: taking `None` apart raises the same error as before.

## The end of the value

The value is freed when the function returns, not when the caller ends.
A caller's unread variable may be there to prevent that:

```python
directory, path = (
    make_files()
)  # directory is a TemporaryDirectory: without it, the files are gone
```

So the value must certainly be a plain one: every assignment to the returned variable is a number, a string, `None`, a comparison with `is` or `in`, a tuple of these, or an operation on them.
Anything else, also `first - second` for parameters, is refused (`value-end-may-matter`), unless `--allow-earlier-release` (`allowEarlierRelease`) accepts it, with the warning `earlier-release`.

The assignment that goes away may also have freed what the caller's variable held before, as after `_, path = make_files()`.
So when the variable may already hold something, that must be a plain value too, or a number from `for _ in range(...)`, or the option is needed.

## Inside `with`

A manager can suppress an exception, and then the function ends without a `return`.
So a `return` of two values may be inside `with` only where each manager certainly lets exceptions through:

- `open(...)`, and those of the standard library that do, such as `threading.Lock()`, `tempfile.TemporaryDirectory()`, `contextlib.closing(...)` and `sqlite3.connect(...)`;
- an object of a class of the workspace without base classes, whose `__exit__` returns nothing, `None` or `False`;
- a function with `@contextlib.contextmanager` whose `yield` is not in a `try` with an `except`, nor in a `with` that may suppress;
- a variable that is only ever assigned one of these;
- an attribute such as `self._lock` that is only ever assigned one of these, where the class assigns it, has no base class, subclass or decorator, and sets no attributes in another way, such as `__getattr__` or `self.__dict__`.

A manager that gets its `__exit__` from an argument is refused, such as `threading.Condition(lock)`.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on one of several returned values (`not-a-returned-value`).
- A `return` does not write out the same number of values, such as `return pair` or `return`, or has `*rest`; the end of the function may be reached; it is a generator or async; or its return annotation does not list the types (`returns-not-supported`).
- The value is something other than a literal or a variable of the function that is certainly assigned (`returned-value-not-removable`): name it with [Extract Variable](extract-variable.md) first.
- A call is anything but the whole right side of one assignment to that number of targets, or a statement by itself; or the variable is read, deleted, or declared somewhere, also in a nested function, or is a global or an attribute (`returned-value-is-used`).
- Not every call can be found: the function is a method, decorated, used as a value, or reachable by its spelling (`calls-not-traced`); or a string, such as a doctest, may call it (`dynamic-access-possible`); or its name has a role, such as `main` in a build file (`runtime-protocol-name`).
- Code may read the caller's variable by its spelling, such as `locals()` (`dynamic-access-possible`).
- Of three values or more, parentheses or a line continuation are next to this one (`returned-value-layout-not-supported`).

When code outside the workspace may call the function, the result has the warning `visible-outside-workspace`.

## Command

```shell
riktig-py remove-unused-returned-value --experimental --workspace . --file src/tennis.py --selection-pattern 'return (lead), result'
```
