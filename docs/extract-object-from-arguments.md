# Extract object from arguments

Groups parameters into a new frozen dataclass, declared above the function (Introduce Parameter Object).
It is a narrow version of the specification's [Extract object from arguments](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-object-from-arguments.md).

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

Another file may call the function too.
Its `from ... import quote` also imports `QuoteLine`, which binds both names at once, so the module runs nothing new; a call `pricing.quote(...)`, where `pricing` is bound only by an import of the module, builds `pricing.QuoteLine(...)`.

## Narrower than the specification

- Only module-level functions, called by a name that a `from` import or the function's own module binds, or as `m.function(...)` with `m` bound only by an import of the module, so no file needs an import of a module it does not already import.
- The grouped parameters are adjacent in the signature, and their arguments are adjacent in every call, so nothing is evaluated in another order.
- A body that assigns a grouped parameter is refused rather than given a local copy.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.
Methods, decorators, recursion, `*` or `**` unpacking in a call, a call that passes none of the group, a function used as a value, defaults that are not constants, a name already in use, and dynamic access.

## Command

```shell
riktig-py extract-object-from-arguments --workspace . --file src/order.py --at 1:5 --parameter price --parameter qty --type-name QuoteLine
```
