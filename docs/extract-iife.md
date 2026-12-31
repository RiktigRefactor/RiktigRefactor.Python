# Extract Non-capturing Lambda / IIFE

Wraps a selected expression, or whole statements of one block, in an immediately invoked lambda or nested function that captures nothing from enclosing functions: it takes what it reads as parameters, and returns what it writes that is read later.

An expression becomes a `lambda`, such as `(lambda subtotal, shipping: subtotal + shipping)(subtotal, shipping)`.
Statements become a nested `def` defined right before its call:

```python
def step(a, b):
    def _extracted1(a):
        a += 1
        b = a * 2
        return a, b

    a, b = _extracted1(a)
    return a, b
```

## All occurrences

`--all --new-name add` makes one lambda, assigns it to `add`, and calls it at every occurrence of the expression in the function, or refuses.
Each call still evaluates the expression where it was, so this works where [Extract Variable](extract-variable.md#all-occurrences) refuses:

```python
def report(a, b, log):
    add = lambda a, b: a + b
    log(add(a, b))
    a = a * 2
    log(add(a, b))
```

- An occurrence is as for [Extract Variable](extract-variable.md#all-occurrences), and each must be accepted alone.
- One in a nested scope is refused, as is a selection at module level or in a class body.
- The function does not use the new name, and nothing may see it by its spelling.

## What is passed and returned

- Parameters are the variables of enclosing functions (and class-level names) that the selection reads; globals and builtins are not passed.
- A variable that the selection assigns is returned when later code can read it, including a later loop iteration or a nested function, and also otherwise unless it only holds [plain values](#objects-that-clean-up-when-they-are-freed).
- One assigned only on some paths is also passed in.
- At module level, every bound variable is returned, since it is a module attribute.
  This is supported when no function or other module uses it and no file uses `__main__`, or the statements only copy constants and names.
- Statements with a `return` become `return _extracted1(...)`.
  Every path through them must return, raise, or never end, or they must end the function's body.
  In an async generator only the latter is possible.
- Comments between the statements move with them.

## Checks

The tool refuses unless it can prove that behavior is preserved, with its own definite-assignment analysis.
After the edit it checks that the file compiles, other names bind as before, the new function holds the selected code with the same meanings, and it has no free variables (also by `symtable`).

## Objects that clean up when they are freed

Freeing an object can run `__del__`, close a file, or delete a `TemporaryDirectory`.
So an assigned variable is returned even if nothing reads it, unless every assignment in the function gives a plain value (number, string, bytes, `True`, `False`, `None`, `...`, tuples and operations of these).
A parameter, attribute, or call result is not plain, whatever its type hint.
Where code reads frame variables, every variable is returned.
A variable that cannot be returned, because it may be unassigned or lost by an exception, is a `def` or `class`, or is assigned by `:=` in an expression, stays inside.

What is not preserved is [when an object is freed](limitations.md#what-a-program-can-observe-about-itself): a value that only the new function holds, or an old value that it replaces, is freed at its return, and an exception keeps its parameters alive.
`with`, `close()`, and `finally` stay where they were.

## Why behavior is preserved

This is the specification's [safety argument](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-iife.md#safety-argument).

1. *Same order and count.*
   The call is where the selection was, and reading its arguments does nothing.
1. *Same values inside.*
   Arguments are the same objects, and nothing else can read or write the variables during the call.
1. *Same values after.*
   What later code can read is returned, and a write that an exception could lose is refused.
1. *Same end of the function.*
   A `return` is accepted only where nothing of the function runs afterwards.
1. *Same operations.*
   Only syntax on an [allow-list](../src/riktigrefactor/extract_iife_allow_list.py) is accepted, so syntax of a later Python is refused.
1. *Same context.*
   Same class and module, and code that looks at its caller is refused.

*Assumptions:* nothing depends on [what a program can observe about itself](limitations.md#what-a-program-can-observe-about-itself), no library reads its caller's variables, and threads do not race on an object.
[hazards.md](hazards.md) answers each hazard, with test cases.

## Refusals

- A `return` that does not end the function, a `break` or `continue` that leaves the selection, `yield`, `await`, `async for`, or `async with`.
- Syntax that is not on the allow-list.
- `super` in a class, `__class__`, `locals`, `vars`, `globals`, `eval`, `exec`, or `dir`, also under another name; for statements, the function may not use these either.
  Another module listing this one is a [limitation](limitations.md#what-a-program-can-observe-about-itself).
- A nested function's variable would be passed or returned, and the workspace spells `__closure__` or `cell_contents`.
- `global` or `nonlocal`, or assigning such a variable or one of an enclosing function; `:=`, `del`, or assignment targets in an expression.
- A condition of `and`, `or`, a chained comparison, or `not` around one, which would be tested twice.
- A needed variable may be unassigned: after a branch, loop, or `del`, or in a `with` other than over the builtin `open`.
- Inside a nested function or generator, a read of an enclosing variable that may change during the selection, before it is copied.
- Writes that an exception could lose, inside `try` or `with`, where later code could see it; safe cases, such as only copying constants, are accepted.
- A variable that only unreachable code reads.
- Functions that capture a variable that later changes, on either side of the call, or that a loop around the selection repeats, unless a builtin such as `sum` uses them up at once.
- With a `return`, a function outside the selection uses a variable that it assigns.
- `except ... as` unbinding a returned variable, or a `def`, class, annotation, or `__future__` import that would change meaning or be lost.
- At module level: lazy imports, variables that other code could read or assign meanwhile, dunder or submodule names.
- In a class body: statements, names that the namespace could hold unseen (metaclass, unknown base, `__qualname__` and the like), and globals with the name of a class variable.
- A bare `raise` in `except*`, an `elif` clause, and positions that cannot hold a lambda.
- A first statement that does not start its line or follows a backslash.
