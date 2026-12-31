# Extract Object from Arguments

Groups parameters into a new frozen dataclass, declared above the function or its class.
It is narrower than the specification's [Extract Object from Arguments](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-object-from-arguments.md).

```python
def quote(sku, price, qty=1):
    return price * qty


quote("a", 2, 3)
```

becomes

```python
@dataclass(frozen=True)
class QuoteLine:
    price: object
    qty: object = 1


def quote(sku, quote_line: QuoteLine):
    return quote_line.price * quote_line.qty


quote("a", QuoteLine(2, 3))
```

A parameter's annotation becomes the field's.
It is refused when evaluating it could run code of the program, or it means something else than a field, as `ClassVar`, `InitVar` and `KW_ONLY` do.

It accepts:

- A module-level function, called by a name that a `from` import or its own module binds, or as `m.function(...)` with `m` bound only by an import, so no file needs an import of another module.
- A method, or `__init__`, of a closed class: defined in the module and bound once, with no base but `object`, no keyword, decorator, or `__getattribute__`, and used only by calling it.
  Every use of a method's name must be `self.method(...)`.
  `__init__` also needs no `__new__`, and no use of `type`, `builtins`, or `.__init__` other than `super().__init__`.
- Grouped parameters that are adjacent in the signature and in every call, so evaluation order stays.

Also refused: other dunder or private methods, decorators, recursion, unpacking in a call, a call that passes none of the group, a function used as a value, a body that assigns a grouped parameter, defaults that are not constants, a name in use, and dynamic access.
