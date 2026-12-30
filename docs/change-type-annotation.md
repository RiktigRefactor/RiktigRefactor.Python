# Change Type Annotation

Gives a parameter, a returned value, a variable or an attribute another type than the one it has, and proves that the program runs the same with it, within its [limitations](limitations.md#change-type-annotation).
**It makes no claim that a type is right.**
Run a type checker, such as mypy, afterwards.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/change-type-annotation.md).

## Before

```python
class Order:
    def total(self, price: Any, tax: float = 0.25) -> Any:
        lines: list = []
```

## After

With the cursor on `total`, and the types `price=float` and `return=float`, then with the cursor on `lines` and the type `list[Line]`:

```python
class Order:
    def total(self, price: float, tax: float = 0.25) -> float:
        lines: list[Line] = []
```

- The cursor and `--type` are those of [Add Type Annotation](add-type-annotation.md), but a type is always needed, and what gets one must have one.
- [`--type-import`](add-type-annotation.md#imports-for-the-types) adds an import that the new type needs.
- Otherwise only the text of the type changes: parentheses around it, and comments outside it, stay.
- An import that only the old type needed stays; [Remove Unused Import](remove-unused-import.md) can remove it.
- The new type must differ in more than its layout.
  `dict[str,int]` and `dict[str, int]` are one type here, while `int` and `"int"` are two, since Python evaluates only the first.
  Of several types, each must differ.

## Why it preserves behavior

What holds for a type that is [added](add-type-annotation.md#why-it-preserves-behavior) holds for the new type.
The old type goes, and three things could miss it.

**Python evaluated it**, before Python 3.14 and without `from __future__ import annotations`, for a function, or for a variable of a module or class.
Then it must be a type that Add Type Annotation would accept there, so that evaluating it certainly did nothing and did not fail.
A type that is only a string does nothing, whatever it says.

**Something read it.**
What could read the new type could read the old one, so one check covers both.
With `--allow-annotation-readers` [you vouch for the readers](add-type-annotation.md#readers-that-you-vouch-for), as for a type that is added.

**The function around it changes.**
A type that names a variable of a function or class around it makes Python keep that variable for the function, also where the type is never evaluated.
So its names must be those of the module, builtins, or names that nothing binds, and not `super` or `__class__`, which keep the class.
`:=`, `yield` and `await` in it are refused too.

A variable in the body of a class can be a field, as for `@dataclass`.
It is accepted only in a class directly in a module that has no decorator, base class, metaclass or subclass, whose body runs nothing, and that is only called or used for its members, where no code of the workspace lists the members of an object or calls `dataclass`.
With `--allow-annotation-readers`, other classes are accepted too, except those whose variables are certainly fields: with `@dataclass`, `NamedTuple` or `TypedDict`.
Frameworks outside the standard library that make fields, such as attrs and pydantic, only give the warning.

## Hazards

The [hazards](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md) of the new type are those of [Add Type Annotation](add-type-annotation.md#hazards).
Those of losing the old one:

| Hazard | Answer |
| --- | --- |
| H-1 Capture, hiding and overloads | Refused when the old type names a variable of a function or class around it: [old-type-that-names-a-variable-of-the-function-around-it](../tests/cases/change-type-annotation/refusals/old-type-that-names-a-variable-of-the-function-around-it/). |
| H-2 Choices made without a name | Refused for `singledispatch` and any other decorator that is not known: [method-of-a-singledispatchmethod](../tests/cases/change-type-annotation/refusals/method-of-a-singledispatchmethod/). |
| H-7 Order and count | Refused where evaluating the old type may have an effect: [old-type-that-calls-something](../tests/cases/change-type-annotation/refusals/old-type-that-calls-something/), [old-type-with-a-subscript-that-runs-code](../tests/cases/change-type-annotation/refusals/old-type-with-a-subscript-that-runs-code/). |
| H-15 Failure | Refused where evaluating the old type may fail: [old-type-that-fails](../tests/cases/change-type-annotation/refusals/old-type-that-fails/). |
| H-18 Attributes and markers tied to a declaration | Refused where something may read the annotations: [read-by-get-type-hints](../tests/cases/change-type-annotation/refusals/read-by-get-type-hints/), [field-of-a-dataclass](../tests/cases/change-type-annotation/refusals/field-of-a-dataclass/). |
| Others | Nothing moves, and the body stays as it is. |

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- What Add Type Annotation refuses for the new type, with the same codes.
- What gets a type has none yet (`not-annotated`); use Add Type Annotation.
- The new type is the old one (`type-not-changed`).
- There is a comment inside the old type (`comment-in-the-type`).
- It is not certain that nothing misses the old type (`old-type-not-certain`).

## Command

```shell
riktig-py change-type-annotation --experimental --workspace . --file src/orders.py --selection-pattern 'def (total)' --type price=float --type return=float
```
