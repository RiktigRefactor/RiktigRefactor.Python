# Introduce Parameter

Turns an expression in a function into a parameter, and passes the expression at every call in the workspace.
It is the inverse of [Replace Parameter with Value](replace-parameter-with-value.md).

```python
def total(price, count):
    return price * count * 1.25

total(price, count=3)
```

With `1.25` selected and the name `tax`, this becomes

```python
def total(price, count, tax):
    return price * count * tax

total(price, count=3, tax=1.25)
```

The parameter comes last (keyword-only after defaults), and only the selected place is replaced.
When the selection is the whole value of `tax = ...`, the first statement, that assignment goes away.

`--use-default-value` leaves every call as it is, and gives the parameter a default, which must be an immutable literal.
This also works for methods, functions used as values, and callers outside the workspace.

## Which expressions

An immutable literal, or a global or builtin bound once for good, can be anywhere in the function.
Any other expression (names, literals, attributes, subscripts, calls, operators, displays) must be evaluated exactly once in each call, before anything can be seen: in a statement directly in the body, after only the docstring, `pass`, and assignments of literals and stable names, and not in a generator or `async` function.
It may read parameters, which become the call's arguments; an argument that is then evaluated twice must be an immutable literal or a variable that certainly keeps its value.
So the caller evaluates it right before the body starts, which cannot be told apart.

## What is refused

- The new name is invalid or in use.
- The selection is in an f-string, pattern, or annotation, or has a comprehension, `lambda`, `await`, `:=`, private name, or something that sees or reports the running function (`locals()`, `warnings`, `logging`).
- It reads a local, or a parameter assigned before, or a condition's truth would be tested twice.
- A name in it would mean something else at a call; no import is added.
- The function has `*args`, `**kwargs`, or a decorator (`@staticmethod` and `@classmethod` are fine with a default).
- Not every call can be found or bound, or the function is called because of its name, as by pytest (a default allows this).

The tool assumes that no code depends on a call failing for too many arguments.
Without a default, callers outside the workspace give the warning `visible-outside-workspace`.
