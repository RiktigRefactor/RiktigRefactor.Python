# Reorder Parameters

Changes the order of a function's parameters (also called Change Signature), and updates every call in the workspace so that each argument still reaches the same parameter.
The cursor is on the function's name, in the `def`, in an import, or in a call.
The specification's page is [refactorings/reorder-parameters.md](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/reorder-parameters.md).

It is [experimental](command-line.md#experimental-refactorings).

## Before

```python
def quote(sku, price, qty):
    return f"{qty} {sku} for {price * qty}"


def order(sku, price):
    return quote(sku, price, 3)


quote(read_sku(), read_price(), read_qty())
```

## After

With the order `sku qty price`:

```python
def quote(sku, qty, price):
    return f"{qty} {sku} for {price * qty}"


def order(sku, price):
    return quote(sku, 3, price)


quote(read_sku(), price=read_price(), qty=read_qty())
```

The body does not change.
A comment beside a parameter or an argument moves with it.
Where the new place has no line for the comment, all comments of that list stay where they are, with the warning `comment-not-moved`.

## What happens to a call

Each call gets the first of these that is safe:

1. The positional arguments change places, when their order of evaluation cannot matter and they still fill the first parameters.
1. The arguments keep their order, and those from the first one that moved on are passed by keyword.
   Python evaluates keyword arguments in the order they are written.
   This also happens when the call leaves out an optional parameter that now comes before one that it passes.
1. With `allowEvaluationOrderChanges`, the arguments change places anyway, and the call gets the warning `evaluation-order-changed`.
1. The refactoring is refused, with a reason for every call that prevents it.

Arguments that are already passed by keyword stay as they are.

An argument cannot be passed by keyword when its parameter is positional-only, when the call also passes arguments that `*args` collects, or when its name is private (`__name`), which Python changes in a class.
Only such calls can need the option.

## When the order cannot matter

For each two arguments that change places, one is stable: it has no effect, cannot fail, and cannot be changed by the other.
Everything else, such as an attribute, an operator, a call, or an f-string, counts as code that may do anything.
Stable are:

- a literal, a signed number, a lambda without default values, and a tuple or list of stable expressions;
- a parameter that is never assigned again or deleted;
- a local variable that is certainly bound by then, is never deleted, is assigned only by the function itself, and is not assigned with `:=` in the other argument;
- a module-level name that is bound once, before anything can read it, and that no other code can set, unless a lazy import binds it or the workspace uses `reload`;
- a builtin that nothing in the workspace can replace.

The same rule holds for default values, and for annotations unless the file has `from __future__ import annotations`, because Python evaluates them in the order of the parameters when the `def` runs.
An annotation is also accepted when it certainly makes a type, such as `Optional[str]`, `dict[str, int]`, or `int | None`, for a Python that has the syntax.
The option does not lift this refusal.

## What is accepted

- A function defined once with `def` or `async def`, at module level or in another function, whose every call can be found: calls by its name, by a name that an import gives it, and as `module.function(...)`.
- Parameters of every kind, each within its part of the declaration: a parameter cannot move across `/`, `*`, or `*args`.
- Calls inside arguments of other calls to the function, in f-strings, decorators, default values, comprehensions, and class bodies.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The new order misses, repeats, or invents a name, changes nothing, or is not a valid declaration (`invalid-order`).
- The cursor is not on a function that a `def` of the workspace defines (`not-a-function`).
- A call may be missed (`calls-not-traced`): the function is a method (also `__init__`), decorated, bound more than once, used as a value (`map(f, ...)`, `functools.partial(f)`, `f.__defaults__`), imported by a star import of a module outside the workspace, or looked up in a class whose metaclass may answer the name.
- Code may name the function by its spelling, or see the order of its parameters (`calls-not-traced` or `dynamic-access-possible`): `locals()`, `vars()`, `dir()`, `eval`, `exec`, frames, `getattr`, `mock.patch`, doctests, a call in a string, or data for `pickle`.
- A name of the function may mean something else when a call runs (`function-may-be-unbound`): a builtin of the same name while the global is unbound, or a module with `__getattr__`.
- unittest, pytest, Python, or a build file may call the function by its name (`runtime-protocol-name`).
- A call unpacks arguments with `*` or `**`, does not match the parameters and so raises, or passes a private name by keyword (`call-not-analyzable`).
- The program can see the source text of a call: in an f-string with `=`, a template string, an annotation, or a type alias (`call-not-analyzable`).
- The order in which a call, the default values, or the annotations are evaluated may matter and cannot be kept (`evaluation-order`).
- A type comment, `# type: (int, str) -> None`, gives the types in the order of the parameters (`function-not-reorderable`).

After the edits, the tool re-parses, compiles, and runs the re-binding check.
It also checks that the syntax tree of each edited module is the old one with exactly the parameters and arguments changed.
Then it finds and binds every call again, and checks that each argument fills the same parameter as before.

## Limitations

- The workspace is taken to be the whole program.
  A public function gets the warning [`visible-outside-workspace`](limitations.md#visible-outside-the-workspace), which matters here: a call from outside still runs, and passes the wrong values.
- What reads the signature is not found, such as `inspect.signature` on an object that `gc` gives.
- When a call returns, CPython frees the values of parameters that nothing else uses in the order of the parameters, so the order of their `__del__` can change.
- Descriptions of parameters in a docstring keep their order.

## Command

```shell
riktig-py reorder-parameters --experimental --workspace . --file src/order.py --at 1:5 --selection-pattern quote --parameters sku qty price
```

`--parameters` names all the parameters, without `*` and `**`.
Add `--allow-evaluation-order-changes` to accept another order of evaluation for the arguments that cannot be passed by keyword.
A result that needed it gets a commit message that starts with `! r`.
