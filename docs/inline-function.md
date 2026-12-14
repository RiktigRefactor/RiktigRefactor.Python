# Inline Function

Replaces a call of a module-level function with the function's body, following the specification's [Inline Function](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/inline-function.md).
Each argument is assigned to a new local named after its parameter, the body's statements come next, and the returned expression takes the call's place.
It is the counterpart of [Extract Non-capturing Lambda / IIFE](extract-iife.md).
The cursor is on the name of the call.

## Before

```python
def area(width, height):
    return width * height


def room(w, h):
    return area(w, h) * 2
```

## After

```python
def area(width, height):
    return width * height


def room(w, h):
    width = w
    height = h
    return (width * height) * 2
```

An argument that is the caller's own parameter of the same name is used as it is, without `points = points`.
Use [Inline Variable](inline-variable.md) to remove the other assignments where you want to, and Rename to rename the new locals.
A recursive call in the body stays a call, so recursion is unrolled one level.

## Options

- `inlineAll` (`--inline-all`): inline every call of the function and delete its `def`; the cursor may also be on the `def`'s name.
  Refused if the function is used other than by calling it by name in its own module.
- `newLocalNames` (`--new-local-name OLD=NEW`, repeatable): the name in the caller of a parameter or local of the function whose own name the caller already uses.

## What is accepted

- The function is a module-level `def` (not `async`), without decorators, type parameters, `*args`, or `**kwargs`, bound by nothing else, never deleted, and with no assignment to `__code__`, `__defaults__`, or `__kwdefaults__` anywhere in the workspace.
- The body is statements followed by one `return` with a value, and has no other `return`; a docstring is dropped.
- The call is in a function body, by the function's name (or a `from module import name` of it), and is evaluated first in its statement: the whole value of a `return`, an expression statement, or an assignment, the condition of an `if`, the iterable of a `for`, or the first operand of an operator, attribute, subscript, or call inside one of those.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on a call of a function defined once by a module-level `def`, or is on the `def` without `inlineAll` (`not-a-function-call`).
- The function is async, decorated, generic, takes `*args` or `**kwargs`, has a dunder name, may be rebound or deleted, or may have its code or defaults replaced (`function-not-inlinable`).
- The body returns early, does not end in `return value`, creates a lambda, function, class, or generator expression, uses `yield`, `await`, `global`, or `nonlocal`, or uses `locals`, `vars`, `dir`, `eval`, `exec`, `globals`, `super`, `__class__`, or frames (`body-not-inlinable`).
- A local of the body might be used before it is assigned, as it could then see a value from an earlier inlined call (`local-may-be-unassigned`).
  A local counts as assigned when it is first bound by an assignment or import, a `for` or `with` target, or an `except` name, and used only after that, inside the part that runs once it is bound: the rest of the assignment's block (or of the body, for one directly in it), or the body of the `for`, `with`, or `except`.
- Something in the statement is evaluated before the call, or the call is in a `while` condition, an `elif`, at module level, in a class body, on a line with other statements, uses `*` or `**`, or its arguments do not match; or the body uses a private name and the call is in a class; or the inlined code would make a string the caller's docstring (`call-not-inlinable`).
- The function returns `and`, `or`, a chained comparison, or `not` or a conditional expression around one, and the call is a condition (of an `if`, an operand of `and`, `or`, or `not`, or the like): the call tests the operand that decides it in the function and again when it is returned, where in the call's place Python would test it once, by jumping (`truth-test-count-changes`).
- The call leaves a parameter to a default other than `None`, `True`, `False`, `...`, or an integer from -5 to 256 (`default-not-copyable`).
- A new local's name is already used in the caller (`local-name-taken`); give it another with `newLocalNames`.
- A global or builtin that the body uses would find something else at the call: an enclosing function of the call binds it, or the call is in another module and it is not a builtin there (`global-resolves-differently`).
- Code that runs before the function's `def` (or the import that binds it in the caller's module) may run the caller, where the call would raise `NameError` (`function-may-be-unbound`).
- With `inlineAll`, the function is used other than by calling it in its own module, calls itself, or its module has `__all__` (`function-used-otherwise`); or its `def` evaluates a non-literal default, or annotations before Python 3.14 (`function-not-inlinable`).
- A `newLocalNames` entry is not a local of the function, not an identifier, starts with `__`, renames a name bound other than by plain assignment, renames a name inside an f-string, or gives two locals the same name (`invalid-local-name`).
- Code may use the function's name, or the caller's new locals, by spelling (`dynamic-access-possible`).
- With `inlineAll`, deleting the `def` would delete its docstring, or a comment that inlining does not copy (on the `def` line, on the `return` line, or above a body that is only a `return`), or would leave a comment that is right above the `def` to describe the next statement (`comment-would-be-lost`).

## Command

```shell
riktig-py inline-function --experimental --workspace . --file src/tennis.py --at 12:16 --selection-pattern area
riktig-py inline-function --experimental --workspace . --file src/tennis.py --at 3:5 --inline-all --new-local-name total=subtotal
```
