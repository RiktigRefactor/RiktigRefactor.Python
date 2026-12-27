# Extract Non-capturing Lambda / IIFE

Extract Non-capturing Lambda / IIFE wraps a selected expression, or whole statements of one block, in an immediately-invoked lambda or nested function that captures nothing from enclosing function scopes: it takes every local it reads as a parameter, and returns every local it writes that the rest of the function reads.

## An expression

An expression becomes a `lambda`:

### Before

```python
def total_cost(price, qty, shipping):
    subtotal = price * qty
    return subtotal + shipping
```

### After

```python
def total_cost(price, qty, shipping):
    subtotal = price * qty
    return (lambda subtotal, shipping: subtotal + shipping)(subtotal, shipping)
```

## Statements

Statements become a nested `def` named `_extractedN` (the first N that the file does not use), defined immediately before its call:

### Before

```python
def step(a, b):
    a += 1
    b = a * 2
    return a, b
```

### After

```python
def step(a, b):
    def _extracted1(a):
        a += 1
        b = a * 2
        return a, b

    a, b = _extracted1(a)
    return a, b
```

## Statements with a `return`

Statements that hold a `return` are accepted anywhere when every path through them returns or raises, and also where only the end of the function's body follows; the call is returned:

### Before

```python
def shipping(weight, zones):
    base = weight * 2
    for zone in zones:
        if zone > base:
            return zone
    return base
```

### After

```python
def shipping(weight, zones):
    base = weight * 2

    def _extracted1(zones, base):
        for zone in zones:
            if zone > base:
                return zone
        return base

    return _extracted1(zones, base)
```

## All occurrences

`--all --new-name NAME` (protocol options `allOccurrences` and `newName`) makes one function for the selected expression, and calls it at every occurrence in the function around the selection, or refuses.
Then the expression has one place to change, and each call still evaluates it there and then.
So it works where [Extract Variable](extract-variable.md#when-the-value-changes-in-the-middle) refuses, because a variable is evaluated once:

### Before

```python
def report(a, b, log):
    log(a + b)
    a = a * 2
    log(a + b)
    return a + b
```

### After, with `--all --new-name add`

```python
def report(a, b, log):
    add = lambda a, b: a + b
    log(add(a, b))
    a = a * 2
    log(add(a, b))
    return add(a, b)
```

- What an occurrence is, and what a refusal names, is the same as for [Extract Variable](extract-variable.md#all-occurrences).
- Each occurrence must be one that this refactoring accepts alone, with everything that it checks; one that it refuses refuses the whole.
  Occurrences in different branches, after `and`, and in loops are fine.
- The lambda is assigned before the statement of the first occurrence, in the innermost block that holds them all, or before a statement around that one when it does not start its line or is an `elif`.
  Making a lambda runs no code, so it does not matter whether an occurrence runs.
- An occurrence in a nested function, lambda, comprehension, or class is refused (`occurrence-not-supported`), and so is a selection at module level or directly in a class body (`statement-not-supported`), where the new variable would be an attribute.
- The function, and code nested in it, does not use the new name (`name-already-used`), and nothing may see it by its spelling (`dynamic-access-possible`).

It is the same as a lambda at each occurrence, since nothing can tell one of them from another: each captures nothing, and is only called.
After the edit the tool checks just that: with the lambda written at each call, the file is the one that separate extractions give, the name is one local that is written once and called once for each occurrence with the variables that the occurrence read, and the lambda has no free variables.

## What is passed and returned

- The parameters are the variables of enclosing functions that the selection reads, in order of first appearance: locals, parameters, variables of enclosing functions, comprehension variables, and (in a class body) class-level names, because a lambda or nested function cannot see them.
- Module globals and builtins are not passed, because Python looks them up by name; a local that shadows one is a local, so it is passed.
- For statements, a variable the selection assigns is returned and assigned back when the rest of the function can read it: anything read after the selection, in a loop that contains the selection, or by a function defined in the function.
  That includes a variable that only the selection reads, when a loop around it repeats it and it may read what an earlier iteration assigned, as in `total += x; last = total`.
  A variable that nothing outside the selection reads is returned too, unless it only ever holds [plain values](#objects-that-clean-up-when-they-are-freed), such as strings and numbers that are written in the code.
- A variable that the selection assigns only on some paths is also passed in, so that it keeps its old value on the others.
- Statements at the top level of a module return and re-assign every variable they bind, even one that nothing else reads, because module variables are attributes of the module that other code can see (`getattr`, `vars`, star imports, code outside the workspace).
  They are supported when no function or other module uses such a variable, and no file uses `__main__`, unless the statements only copy constants and names into plain names, which cannot run other code.
- Statements with a `return` of the function pass no variable back, because the function ends with them; the call is `return _extracted1(...)`.
  They can be in a branch, a loop, a `try`, or a `with` when no path goes on after them: each one returns, raises, or never ends, as in `while True:` without a `break`.
  Where a path can fall off their end, they have to be last in the function's body, or in a branch of an `if` or `match` that is; that path returns `None`, from the new function as from the original.
  Inside a `try` or `with`, a variable that they assign and that other code could still see, in a `finally` or `except` clause or after a context manager that suppresses the exception, is refused (`writes-lost-on-exception`).
  In an async generator, which cannot return a value, the call is a statement of its own, so there only the end of the function's body may follow.
  They may return a function or class that they define, as a decorator returns its wrapper; only its `__qualname__` changes (see [limitations](limitations.md#extract-non-capturing-lambda--iife)).
- An import in the statements whose name is used afterwards (at module level, always) returns the name like a variable; the post-edit check is told that this name is no longer an import alias.
  `import a.b` binds `a`, and that is the name returned.
- Statement lines are indented one more level, except lines inside a multi-line string.
  Comments between and after the statements move with them; comment lines above the first selected statement stay where they are.

## Checks

The tool refuses unless it can prove that behavior is preserved.
It runs its own definite-assignment analysis, because passing a variable that might not be assigned yet would fail earlier than the original code did.
After the edit it checks the result in four ways:

1. the edited file compiles;
2. every name outside the edited text still binds to the same symbol;
3. the code inside the generated function is the selected code, node by node and in order, and each name in it means what it meant before, where a variable that became a parameter means that parameter; every other name in the new text is one the tool generated;
4. the generated function has no free variables, checked both in the tool's binding model and in CPython's `symtable` (the symbol table's free variables are empty, and the function declares no `global` or `nonlocal` names).

## Objects that clean up when they are freed

CPython frees an object when its last reference goes away, and the variables of the generated function go away when it returns.
Some objects then do something: `__del__` runs, an unclosed file is flushed and closed, or a suspended generator runs its `finally`.
In the original, a variable of the function keeps its value until it is assigned again or the function ends.
In `directory = TemporaryDirectory()` and `path = directory.name`, the files behind `path` are gone once nothing holds `directory`, which nothing reads.
So a variable of the function that the statements assign, in any way, is returned and assigned by the caller, whether or not anything reads it later.

Only a variable that never holds more than a plain value stays inside when nothing reads it later: nothing happens when such a value is freed.
A plain value is a number, string, bytes, `True`, `False`, `None`, `...`, or a tuple of these, and every assignment of the variable in the function must give one: a literal, an operator, a conditional expression or a comparison on plain values, `not`, a single `is` or `in`, an f-string with more than one part, or another such variable.
A parameter, an attribute, and the result of a call or of an operator on them can be an object of any class, also where a type hint says `int`, so `lead = first - second` is returned.
Extract the statements after such an assignment instead, and the variable becomes a parameter.
Where code of the workspace reads the variables of a frame, as with `f_locals`, every variable is returned.

Where it cannot be returned, because it may not be assigned at the end, it is a `def` or `class` that nothing reads later, an exception could lose it, or it is assigned by `:=` in a selected expression, it is not returned.

What the tool does not preserve is when an object is freed, which the Python language reference does not promise ([garbage collection timing](limitations.md#what-a-program-can-observe-about-itself)):

- a value that only a variable of the generated function holds is freed when the call returns, not when the function ends;
- the old value of a variable that the selection assigns again or deletes is freed when the call returns, not at the assignment;
- an exception that leaves the generated function keeps its parameters until the exception is handled.

Cleanup at a fixed point in the code is preserved: a `with` statement moves as a whole or stays outside, and an explicit `close()`, or a generator's `finally` that the program itself runs, stays where it was.

## Why behavior is preserved

This is the specification's [safety argument](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-iife.md#safety-argument) for Python.

1. *Same order and count.*
   The call is where the selection was, and its arguments are plain variables that are definitely assigned, so reading them does nothing.
1. *Same values inside.*
   Arguments are the same objects, not copies; only the variables are copied.
   No other function, generator, or thread can write such a variable, or read the one that is written inside, until the call returns; otherwise the tool refuses.
1. *Same values after.*
   Each variable that the selection can write and later code can read is returned and assigned.
   Where an exception could leave the selection after such a write and later code could see it, the tool refuses.
1. *Same end of the function.*
   A `return` of the function is accepted only in a selection that ends the function's body, outside every other statement, so no loop, `finally` clause, or context manager around the selection runs afterwards.
   Every path through the selection then ends the function: with a value, with `None` at the end of the body, or with an exception.
   The new function gives the same value or exception, and `return` passes it on at once, also as the value of a generator or a coroutine.
   The function's variables are gone then, except for a function or generator expression made before the selection that uses one: the tool refuses when the selection assigns a variable that such code uses.
1. *Same operations.*
   The selection may hold only the syntax on an [allow-list](../src/riktigrefactor/extract_iife_allow_list.py), and be only in the positions on it, each with the reason that it means the same inside a function.
   Everything else is refused, including syntax that a later Python adds.
1. *Same context.*
   The function is in the same class and module, so private names, globals, and builtins mean the same.
   Code that looks at its caller (`super()`, `locals()`, `eval`, `f_locals`) is refused, also under another name.

*Assumptions:* nothing depends on [what a program can observe about itself](limitations.md#what-a-program-can-observe-about-itself), such as its frames and its weak references; a library does not read the variables of its caller; threads do not race with the selection on an object.
[hazards.md](hazards.md) answers each hazard, with test cases.

## Refusals

The codes are in [refusal-codes.md](../refusal-codes.md). The selection is refused when:

- it contains a `return` and is not the end of the function's body (the last statements inside an `if`, loop, `try`, or `with` are not), or a `break` or `continue` that leaves it, `yield`, `await`, `async for`, or `async with`;
- it has syntax that is not on the allow-list;
- it uses `super` in a class, or `__class__`, or `locals`, `vars`, `globals`, `eval`, `exec`, or `dir`, or can call one of them under another name; statements are also refused when their function uses `locals`, `vars`, `eval`, `exec`, or `dir`, because they could see the new local function or the missing assignments.
  This looks only in the same module: at module level the new function `_extracted1` is a global, and another module's `vars(lib)` or `dir(lib)` lists it, which is [listing reflection](limitations.md#what-a-program-can-observe-about-itself) and not refused;
- a variable that a nested function uses would be a parameter or be returned, and a file of the workspace spells `__closure__` or `cell_contents`, through which code can write the variable (an attribute that is spelled by joining strings is not found);
- it contains a `global` or `nonlocal` declaration, or assigns a variable declared that way, or a variable of an enclosing function;
- the expression is `and`, `or`, a chained comparison, or `not` or a conditional expression around one, and is a condition (of an `if`, `elif`, `while`, `assert`, conditional expression, comprehension, or `match` guard, or a branch of a conditional expression that is one) or an operand of `and`, `or`, or `not`: Python tests such a condition by jumping, so `if a and b:` tests `a` once, where a function that returns `a and b` tests `a`, and the `if` tests the `a` it returned again;
- an expression assigns with `:=`, deletes, or is itself assigned or deleted; statements delete a variable that is declared outside them;
- a variable it needs might not be assigned yet, including a variable that the body of a loop around the selection deletes (an earlier iteration may have), a loop variable after the loop, a variable assigned in only one branch, and a variable assigned in a `with` block (a context manager can swallow the exception), unless each context manager is a call of the builtin `open`, whose file lets every exception go on, and nothing may bind or replace `open` (a star import of a module of the workspace, `builtins.open = ...`, or a string such as `"builtins.open"` that `mock.patch` takes).
  The analysis knows that `for`/`else` assigns on every path, that a `match` guard can read the names its pattern captured, that an operand evaluated earlier in the same statement assigned a variable with `:=`, and that a free variable of an enclosing function assigned only after the function was defined can be passed when the expression is a straight line of reads and operators (no calls, no `and`/`or`/conditionals, no comprehensions);
- the selection, inside a nested function or generator expression, reads a variable of an enclosing function that is not assigned exactly once before the selection (or never, for a parameter), and that read is not among the selection's first steps: the owner could be a suspended generator or coroutine that the selection resumes, or be running in another thread, and the call copies the variable before the selection runs.
  Loading names and constants, and building tuples, lists, and slices, run no code; any other step can (an operator, attribute access, a call, a truth test, formatting, unpacking, or an assignment, which can free the old value), so every read of the variable must come before the first such step (of the first statement, for statements), as in `value.upper()`, `report(value)` with `report` a local, or `text = value.upper()` followed by anything that does not read `value`.
  A read inside a loop or a comprehension, or after a call, comes too late.
  The names loaded before the last such read must be constants, variables that only the selection's function assigns, or variables assigned once before the selection: a global or a builtin, as in `print(value)`, can be assigned by another thread between its read and the variable's, and two such variables must be read in the order they are passed;
- statements assign a variable that the rest of the function reads, inside a `try` body (with an except or finally clause), an except or else clause of a `try` that has a finally clause, or a `with` body, and an exception could leave the selection after an assignment.
  Not when every statement after the first assignment only copies constants and local variables of the function that the statements do not change, so none can raise (a global or a builtin may be missing); nor around a `try` without a finally clause whose except clauses each only return or raise, reading nothing that the statements assign, or a `with` whose context managers are all calls of the builtin `open`, where the try statements and with statements around it are judged on their own.
  That cannot happen when the first statement that assigns such a variable is the last statement and its assignment is the final step: a single `name = value`, `a, b = value`, `a, b = c = value` (a chained assignment stores each target before it unpacks the next, so only its first target may unpack), `name += value`, or a one-name import, with no `:=` in it;
- only code after a `return` or `raise`, which never runs, reads a variable from outside the selection: nothing needs its value, but without a parameter the name would mean another variable;
- it contains a `return`, and a function or generator expression made outside the selection uses a variable that the selection assigns, even when the selection only copies plain values: nothing is assigned back;
- a function created in the selection uses a variable that changes after it was copied (a variable assigned more than once, assigned after the selection or in a loop that holds it, deleted anywhere, or bound by `except ... as`, which unbinds it at the end of the clause); a function outside the selection uses a variable that the selection assigns and the selection could run code or raise, which would leave the function with only some of its writes done (not when it only copies constants, and names that are bound, into plain names: a variable of the function, which must be bound to be passed, a global that a statement that always runs binds before anything reads it, or a builtin, unpacking a tuple or list display into as many names as it has items); or a nested function assigns a variable the selection uses, or a generator expression does with `:=`, unless a builtin such as `any` uses it up at once;
- a loop or comprehension around the selection repeats it, and a function, generator expression, or method created in it uses a variable that it assigns: every iteration shares that variable, and each call of the generated function would have its own.
  Only a listed argument of a builtin that uses it up at once and then drops it is fine: a generator expression as the first positional argument of `sum`, `any`, `all`, `sorted`, `list`, `tuple`, `set`, `frozenset`, `dict`, or `next`, or as the only one of `min` or `max`, and the `key` function of `min`, `max`, or `sorted`; any other argument, such as `dict(key=lambda: v)`, counts as kept;
- an `except ... as name` clause in the statements unbinds a variable that would be returned;
- statements define a function or class that the rest of the function uses (at module level, any), or are at module level and contain an annotated assignment (`x: int = 1` records `__annotations__`), or a `from __future__` import, or only their annotation `x: int` makes `x` a local variable, or only they bind a variable that the rest of the function uses and that the call would not assign;
- statements at module level contain a lazy import, or assign a variable that one binds, or contain or use any import where a file names `__lazy_modules__` or `sys.set_lazy_imports`: only an import at module level is lazy;
- statements at module level assign a variable that code could read or assign while they run, also through `__main__`, or through an import of the module by a shorter name (`module-may-have-another-name`);
- statements at module level assign a name that the import system uses: any dunder name, such as `__path__`, and the name of a submodule of the package;
- the statements are an `elif` clause;
- in a class body, a function or comprehension in the selection reads a global with the name of a class variable that would become a parameter;
- the statements are directly in a class body, include a docstring, or contain `from m import *`;
- an expression is in a class body whose namespace could hold names the analysis cannot see: the class has a keyword (such as `metaclass=`) or a base that is not a builtin class or a plain class of the same file, the class body uses `locals`, `vars`, `eval`, `exec`, or `dir`, or the expression reads a name that Python itself puts there, such as `__qualname__`, `__module__`, `__doc__`, or `__firstlineno__`;
- statements in an `except*` clause have a bare `raise`: Python puts a re-raised exception back in its group only when its traceback is the same, and the generated function adds an entry;
- the position cannot hold a lambda: inside an f-string, a match pattern, an annotation, a definition with type parameters, or as the callee of a call with keyword arguments;
- the first selected statement does not start its line, or continues the line before it after a backslash (`base = 1; \` and then the statement), where the `def` cannot go (`invalid-selection`).

## Command

```shell
riktig-py extract-iife --workspace . --file src/order.py --range 12:5-14:20
```

```shell
riktig-py extract-iife --workspace . --file src/order.py --selection-pattern 'log\((a \+ b)\)' --all --new-name add
```

See [the command line](command-line.md) for the options every command accepts.
