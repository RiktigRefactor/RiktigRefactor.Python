# Extract IIFE

Extract IIFE wraps a selected expression, or whole statements of one block, in an immediately-invoked lambda or nested function that captures nothing from enclosing function scopes: it takes every local it reads as a parameter, and returns every local it writes that the rest of the function reads.

An expression becomes a `lambda`:

```python
# Before
def total_cost(price, qty, shipping):
    subtotal = price * qty
    return subtotal + shipping

# After
def total_cost(price, qty, shipping):
    subtotal = price * qty
    return (lambda subtotal, shipping: subtotal + shipping)(subtotal, shipping)
```

Statements become a nested `def` named `_extractedN` (the first N that the file does not use), defined immediately before its call:

```python
# Before
def step(a, b):
    a += 1
    b = a * 2
    return a, b

# After
def step(a, b):
    def _extracted1(a):
        a += 1
        b = a * 2
        return a, b
    a, b = _extracted1(a)
    return a, b
```

## What is passed and returned

- The parameters are the variables of enclosing functions that the selection reads, in order of first appearance: locals, parameters, variables of enclosing functions, comprehension variables, and (in a class body) class-level names, because a lambda or nested function cannot see them.
- Module globals and builtins are not passed, because Python looks them up by name; a local that shadows one is a local, so it is passed.
- For statements, a variable the selection assigns is returned and assigned back when the rest of the function can read it: anything read after the selection, in a loop that contains the selection, or by a function defined in the function.
  That includes a variable that only the selection reads, when a loop around it repeats it and it may read what an earlier iteration assigned, as in `total += x; last = total`.
  A variable that is only assigned, or always assigned before it is read, stays inside, unless its object may [do something when it is freed](#objects-that-clean-up-when-they-are-freed).
- A variable that the selection assigns only on some paths is also passed in, so that it keeps its old value on the others.
- Statements at the top level of a module return and re-assign every variable they bind, even one that nothing else reads, because module variables are attributes of the module that other code can see (`getattr`, `vars`, star imports, code outside the workspace).
  They are supported when no function or other module uses such a variable, and no file uses `__main__`, unless the statements only copy constants and names into plain names, which cannot run other code.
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
Some objects then do something: a file is written and closed, a temporary directory is removed, a suspended generator runs its `finally`, a `memoryview` unlocks its buffer, and `__del__` runs.
So a variable that the statements assign is also returned when nothing reads it later, unless its value is [proven](../src/riktigrefactor/object_lifetimes.py) to do nothing when it is freed:

- constants, strings, numbers, classes, and modules, functions whose defaults and variables of enclosing functions are such values, and the results of operators, unless a class of the workspace defines the operator to give something else;
- containers, exceptions, slices, and objects of workspace classes without `__del__`, that hold only such values;
  a class has `__del__` when it or a base defines it in its body, and every class of the workspace may have it when code gives one `__del__` in another way: by assignment, `setattr`, `type()`, or a name or key that is computed;
  a class with a decorator of the workspace, or a base of Python that has `__del__` (derived from the running Python) while the class overrides any method, as a subclass of `io.StringIO` that overrides `close`, is not proven;
  an object of a class of Python with `__del__` is not proven either, except `io.StringIO` and `io.BytesIO`, whose `__del__` only frees memory;
- the results of workspace functions that give only such values, and of builtins, methods, and standard-library functions that are known to;
  a method can give a copy, a view, or an iterator of what its object and its arguments hold, as `copy`, `get`, `setdefault`, `items`, and `values` do, so its result is proven only when they are;
  what a container holds is followed through every binding that gives it, such as `alias = box`, a walrus, a conditional expression, or a loop over a display, and through copies; a binding that cannot be followed exactly, such as unpacking, makes what it holds unproven;
  a function of the standard library or outside the workspace may give back what its arguments hold, as `heapq.heappop` does, so its result is proven only when they are;
  for the methods of Python's containers, only the arguments that can come back count, such as the default of `get` and `pop` but not the key, and the methods of text and numbers that no other type of Python has give only new text and numbers (both derived from the running Python);
- values that another variable, an attribute, or a container still holds;
- what a `with` statement binds, because it cleans up at its own end, unless it is an object of a workspace class with `__del__`.

The result of any other function outside the workspace is not proven, so it is returned too.

A container or object that the program visibly makes is followed through all its uses, also through other variables, what it holds, and functions that get it.
It holds what its methods and those functions put in.
After a use that is not known to only read it, such as an argument of a function outside the workspace that is not in the tool's lists, it may hold anything, so it is returned too.

The statements are refused with `resource-freed-earlier` when such a variable cannot be returned: it is not always assigned, it is assigned by `:=` in a selected expression, or an exception in a `try` or `with` statement could lose it.
They are also refused when they assign a variable whose old value is not proven to do nothing, and then do more.
  That proof comes from how the old value was made; a value read from an element or an attribute, or by `getattr`, is not proven, since the container or object may have let it go before the selection.
Python frees the old value at the assignment, but the caller's variable would keep it until the generated function returns.
That is so for a variable that each iteration of a loop assigns again, such as `response = client.get(url)` in a loop, when the selection does more after the assignment.

An exception that leaves the generated function keeps its parameters until the exception is handled.
So the selection is refused when it is in the body of a `try`, an `except` or `finally` clause assigns or deletes a variable that the selection reads, and that variable visibly holds an object that cleans up.
The same applies to assignments after the `try`, when an `except` clause binds the exception, which the function could keep.

What is left is a [limitation](limitations.md#what-a-program-can-observe-about-itself).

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

- it contains `return`, a `break` or `continue` that leaves it, `yield`, `await`, `async for`, or `async with`;
- it has syntax that is not on the allow-list;
- it uses `super` in a class, or `__class__`, or `locals`, `vars`, `globals`, `eval`, `exec`, or `dir`, or can call one of them under another name; statements are also refused when their function uses `locals`, `vars`, `eval`, `exec`, or `dir`, because they could see the new local function or the missing assignments.
  This looks only in the same module: at module level the new function `_extracted1` is a global, and another module's `vars(lib)` or `dir(lib)` lists it, which is [listing reflection](limitations.md#what-a-program-can-observe-about-itself) and not refused;
- it contains a `global` or `nonlocal` declaration, or assigns a variable declared that way, or a variable of an enclosing function;
- an expression assigns with `:=`, deletes, or is itself assigned or deleted; statements delete a variable that is declared outside them;
- a variable it needs might not be assigned yet, including a variable that the body of a loop around the selection deletes (an earlier iteration may have), a loop variable after the loop, a variable assigned in only one branch, and a variable assigned in a `with` block (a context manager can swallow the exception).
  The analysis knows that `for`/`else` assigns on every path, that a `match` guard can read the names its pattern captured, that an operand evaluated earlier in the same statement assigned a variable with `:=`, and that a free variable of an enclosing function assigned only after the function was defined can be passed when the expression is a straight line of reads and operators (no calls, no `and`/`or`/conditionals, no comprehensions);
- the selection, inside a nested function or generator expression, reads a variable of an enclosing function that is not assigned exactly once before the selection (or never, for a parameter), and that read is not among the selection's first steps: the owner could be a suspended generator or coroutine that the selection resumes, or be running in another thread, and the call copies the variable before the selection runs.
  Loading names and constants, and building tuples, lists, and slices, run no code; any other step can (an operator, attribute access, a call, a truth test, formatting, unpacking, or an assignment, which can free the old value), so every read of the variable must come before the first such step (of the first statement, for statements), as in `value.upper()`, `report(value)` with `report` a local, or `text = value.upper()` followed by anything that does not read `value`.
  A read inside a loop or a comprehension, or after a call, comes too late.
  The names loaded before the last such read must be constants, variables that only the selection's function assigns, or variables assigned once before the selection: a global or a builtin, as in `print(value)`, can be assigned by another thread between its read and the variable's, and two such variables must be read in the order they are passed;
- statements assign a variable that the rest of the function reads, inside a `try` body (with an except or finally clause), an except or else clause of a `try` that has a finally clause, or a `with` body, and an exception could leave the selection after an assignment.
  That cannot happen when the first statement that assigns such a variable is the last statement and its assignment is the final step: a single `name = value`, `a, b = value`, `name += value`, or a one-name import, with no `:=` in it;
- a function created in the selection uses a variable that changes after it was copied (a variable assigned more than once, assigned after the selection or in a loop that holds it, deleted anywhere, or bound by `except ... as`, which unbinds it at the end of the clause); a function outside the selection uses a variable that the selection assigns and the selection could run code (not when it only copies constants and names into plain names); or a nested function assigns a variable the selection uses, or a generator expression does with `:=`, unless a builtin such as `any` uses it up at once;
- a loop or comprehension around the selection repeats it, and a function, generator expression, or method created in it uses a variable that it assigns: every iteration shares that variable, and each call of the generated function would have its own.
  A generator expression that is an argument of a builtin that uses it up at once (`sum`, `any`, `all`, `min`, `max`, `sorted`, `list`, `tuple`, `set`, `frozenset`, `dict`, `next`), and a `key` function of one of them, are fine;
- an `except ... as name` clause in the statements unbinds a variable that would be returned;
- statements define a function or class that the rest of the function uses (at module level, any), or are at module level and contain an annotated assignment (`x: int = 1` records `__annotations__`), or a `from __future__` import, or only their annotation `x: int` makes `x` a local variable;
- statements at module level contain a lazy import, or assign a variable that one binds, or contain or use any import where a file names `__lazy_modules__` or `sys.set_lazy_imports`: only an import at module level is lazy;
- statements at module level assign a variable that code could read or assign while they run, also through `__main__`, or through an import of the module by a shorter name (`module-may-have-another-name`);
- statements at module level assign a name that the import system uses: any dunder name, such as `__path__`, and the name of a submodule of the package;
- the statements are an `elif` clause;
- in a class body, a function or comprehension in the selection reads a global with the name of a class variable that would become a parameter;
- the statements are directly in a class body, include a docstring, or contain `from m import *`;
- an expression is in a class body whose namespace could hold names the analysis cannot see: the class has a keyword (such as `metaclass=`) or a base that is not a builtin class or a plain class of the same file, the class body uses `locals`, `vars`, `eval`, `exec`, or `dir`, or the expression reads a name that Python itself puts there, such as `__qualname__`, `__module__`, `__doc__`, or `__firstlineno__`;
- statements in an `except*` clause have a bare `raise`: Python puts a re-raised exception back in its group only when its traceback is the same, and the generated function adds an entry;
- the position cannot hold a lambda: inside an f-string, a match pattern, an annotation, a definition with type parameters, or as the callee of a call with keyword arguments.

## Command

```shell
riktig-py extract-iife --workspace . --file src/order.py --range 12:5-14:20
```

See [the command line](command-line.md) for the options every command accepts.
