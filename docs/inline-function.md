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

An argument that is a variable of the caller with the parameter's name, and that certainly has a value, is used as it is, without `points = points`.
Use [Inline Variable](inline-variable.md) to remove the other assignments where you want to, and Rename to rename the new locals.
The returned expression gets parentheses by the same rule as in [Inline Variable](inline-variable.md).
A recursive call in the body stays a call, so recursion is unrolled one level.

## Options

- `inlineAll` (`--inline-all`): inline every call of the function and delete its `def`; the cursor may also be on the `def`'s name.
  Refused if the function is used other than by calling it by name in its own module.
- `newLocalNames` (`--new-local-name OLD=NEW`, repeatable): the name in the caller of a parameter or local of the function that cannot have its own name in the caller.

## Names that the caller has already

A parameter or local of the function can share a variable of the caller with the same name when nothing can see that the inlined code assigns it:

### Before

```python
def describe(count):
    word = "none"
    word = name_of(count, word)
    return word
```

### After

```python
def describe(count):
    word = "none"
    if count:
        word = "one"
    return word
```

- The statement of the call assigns the variable, as here, and no other part of it reads the variable.
  In a `try` or `with`, no code outside its block may read it either, since the function can raise halfway.
- Or nothing reads the variable after the call, not even the next iteration of a loop, and it only ever holds plain values, such as numbers and strings that are written in the code.
  Another object would be freed earlier, which matters for a `TemporaryDirectory`.
- In both cases, no nested function uses the variable, and no argument reads it after its parameter was assigned: `pair(second, first)` for parameters `first, second` is refused.

A nested function or comprehension with its own variable of that name does not count.
When the statement would become `word = word`, it goes away.

## What is accepted

- The function is a module-level `def` (not `async`), without decorators, type parameters, `*args`, or `**kwargs`, bound by nothing else, never deleted, and with no assignment to `__code__`, `__defaults__`, or `__kwdefaults__` anywhere in the workspace.
- The body is statements followed by one `return` with a value, and has no other `return`; a docstring is dropped.
- The call is in a function body, by the function's name (or a `from module import name` of it), and is evaluated first in its statement: the whole value of a `return`, an expression statement, or an assignment, the condition of an `if`, the iterable of a `for`, or the first operand of an operator, attribute, subscript, or call inside one of those.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on a call of a function defined once by a module-level `def`, or is on the `def` without `inlineAll` (`not-a-function-call`).
- The function is async, decorated, generic, takes `*args` or `**kwargs`, has a dunder name, may be rebound or deleted (also by `mock.patch.multiple("shop", **fakes)`, where the names are computed), or may have its code or defaults replaced (`function-not-inlinable`).
- The body returns early, does not end in `return value`, creates a lambda, function, class, or generator expression, uses `yield`, `await`, `global`, or `nonlocal`, or uses `locals`, `vars`, `dir`, `eval`, `exec`, `globals`, `super`, `__class__`, or frames, also through functions such as `traceback.extract_stack` (`body-not-inlinable`).
- A local of the body might be used before it is assigned, as it could then see a value from an earlier inlined call (`local-may-be-unassigned`).
  A local counts as assigned where every path from the start of the function assigns it, as in every branch of an `if` with an `else`, or raises an error; a `with` block can end early, unless it only opens files, and a loop may not run.
  A local that is deleted is refused.
- Something in the statement is evaluated before the call, or the call is in a `while` condition, an `elif`, at module level, in a class body, on a line with other statements, uses `*` or `**`, or its arguments do not match; or the body uses a private name and the call is in a class; or the inlined code would make a string the caller's docstring (`call-not-inlinable`).
- The function returns `and`, `or`, a chained comparison, or `not` or a conditional expression around one, and the call is a condition (of an `if`, an operand of `and`, `or`, or `not`, or the like): the call tests the operand that decides it in the function and again when it is returned, where in the call's place Python would test it once, by jumping (`truth-test-count-changes`).
- The call leaves a parameter to a default that is not a literal of an immutable type: a number, string, bytes, `True`, `False`, `None`, `...`, or a tuple of these (`default-not-copyable`).
- A new local's name is already used in the caller, and [cannot share its variable](#names-that-the-caller-has-already) (`local-name-taken`); give it another with `newLocalNames`.
- A global or builtin that the body uses would find something else at the call: an enclosing function of the call binds it, or the call is in another module and it is not a builtin there, or code may set the name on one of the modules, as `mock.patch("shop.open")` and `shop.open = ...` do (`global-resolves-differently`).
- Code that runs before the function's `def` (or the import that binds it in the caller's module) may run the caller, where the call would raise `NameError` (`function-may-be-unbound`).
- With `inlineAll`, the function is used other than by calling it in its own module, calls itself, or its module has `__all__` (`function-used-otherwise`); or its `def` evaluates a non-literal default, or annotations before Python 3.14 (`function-not-inlinable`).
- A `newLocalNames` entry is not a local of the function, not an identifier, starts with `__`, renames a name bound other than by plain assignment, renames a name inside an f-string, or gives two locals the same name (`invalid-local-name`).
- Code may use the function's name, or the caller's new locals, by spelling (`dynamic-access-possible`).

## Command

```shell
riktig-py inline-function --experimental --workspace . --file src/tennis.py --at 12:16 --selection-pattern area
riktig-py inline-function --experimental --workspace . --file src/tennis.py --at 3:5 --inline-all --new-local-name total=subtotal
```
