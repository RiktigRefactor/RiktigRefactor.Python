# Extract Object from Arguments

Groups parameters into a new frozen dataclass, declared above the function (Introduce Parameter Object).
It is a narrow version of the specification's [Extract Object from Arguments](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-object-from-arguments.md).

## Before

```python
def quote(sku, price, qty=1):
    return price * qty


print(quote("a", 2, 3))
```

## After

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLine:
    price: object
    qty: object = 1


def quote(sku, quote_line: QuoteLine):
    return quote_line.price * quote_line.qty


print(quote("a", QuoteLine(2, 3)))
```

The parameter name defaults to the type name in snake case.
A parameter's annotation becomes the field's annotation.
`@dataclass` evaluates it, also where Python did not evaluate that of the parameter, and `ClassVar`, `InitVar` and `KW_ONLY` mean something else than a field, under any name.
So it is refused (`parameters-not-groupable`) unless it is made only of classes, types and type variables of the workspace and the standard library, such as `list[Order] | None`, and evaluating it runs no code of the program.

A method of a class works the same way, with the new class declared above the class, when every use of an attribute with the method's name is a call `self.method(...)` in a method of that class.
`__init__` works too, when its class is called only by name (`Order(...)`, in any file, as for a function), defines no `__new__`, and nothing uses `.__init__` other than `super().__init__` or uses `type` (or the `builtins` module), which could give the class to code that calls it without naming it.
The class must be closed: defined directly in the module and bound once, with no base other than `object`, no class keyword, decorator, or `__getattribute__`, and used only by calling it, so `self` is always an instance of it and those calls are all the method's calls.

Another file may call the function too.
Its `from ... import quote` also imports `QuoteLine`, which binds both names at once, so the module runs nothing new; a call `pricing.quote(...)`, where `pricing` is bound only by an import of the module, builds `pricing.QuoteLine(...)`.

## Narrower than the specification

- Only module-level functions, and methods of a closed class (above), called by a name that a `from` import or the function's own module binds, or as `m.function(...)` with `m` bound only by an import of the module, so no file needs an import of a module it does not already import.
- The grouped parameters are adjacent in the signature, and their arguments are adjacent in every call, so nothing is evaluated in another order.
- A body that assigns a grouped parameter is refused rather than given a local copy.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.
Methods of classes that are not closed, dunder methods other than `__init__`, private (`__name`) methods, a use of a method's name other than `self.method(...)`, decorators, recursion, `*` or `**` unpacking in a call, a call that passes none of the group, a function used as a value, defaults that are not constants, a name already in use, and dynamic access.

## Command

```shell
riktig-py extract-object-from-arguments --experimental --workspace . --file src/order.py --at 1:5 --parameter price --parameter qty --type-name QuoteLine
```
