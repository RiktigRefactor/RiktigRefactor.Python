# Add Type Annotation

Adds the types that you give to the parameters and the returned value of a function, or to a variable or an attribute, and proves that the program runs the same with them, within its [limitations](limitations.md#add-type-annotation).
**It makes no claim that a type is right.**
Run a type checker, such as mypy, afterwards.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/add-type-annotation.md).

## Before

```python
class Order:
    def total(self, price, tax=0.25):
        return price * (1 + tax)
```

## After

With the cursor on `total`, and the types `price=float`, `tax=float` and `return=float`:

```python
class Order:
    def total(self, price: float, tax: float = 0.25) -> float:
        return price * (1 + tax)
```

- With the cursor on a parameter, `--type float` is its type.
- With the cursor on the name of a function, `--type float` is the type of the returned value.
- With the cursor on the target of an assignment, such as `lines = []` or `self.count = 0`, `--type` is the type of the variable or attribute: `lines: list[str] = []`.
- Without `--type`, a function that certainly returns nothing gets `-> None`.
  It has no `yield`, returns no value, and does more than `pass` or `raise`.
  No other type is ever guessed.
- With `--type-import 'from shop import Order'`, an [import that a type needs](#imports-for-the-types) is added.
  `from __future__ import annotations` never is, since it would change the other annotations of the file.

## Why it preserves behavior

An annotation can be seen in two ways.

**Python evaluates it** when it runs the `def`, before Python 3.14 and without `from __future__ import annotations`.
Then every name in the type must be a builtin, or a global that the module itself certainly binds before: by one statement that always runs, and is in no `if` or `try`, and without a `del`, an `except ... as` or a `global` that could take it away.
For a `def` or a variable directly in the body of the module, that statement must be above it: the body runs from the top and stops at the first exception, so what an import cycle or a function runs earlier does not matter.
Code that deletes or replaces the name in another way, such as `drop.__globals__.pop("Any")`, is not looked for: see the [limitations](limitations.md#add-type-annotation).
The tool also evaluates the type itself, with the real objects of the standard library, on the project's Python version, so `int | None` is refused on Python 3.9.
A quoted type is not evaluated.

**Something reads it**, as `typing.get_type_hints`, `inspect.signature`, `functools.singledispatch`, `@dataclass`, and many frameworks do.
There is no list of frameworks.
These are the ways to visibly get the function, and each must be ruled out:

| Way | Accepted |
| --- | --- |
| A decorator | Only those of the standard library that are known not to look, such as `@staticmethod`, `@property`, `@lru_cache`, and `@contextmanager`, and the marks of pytest itself, such as `@pytest.mark.parametrize` |
| The function is used as a value | Only when the workspace imports nothing but itself and the standard library, and has no code that reads annotations; `sorted(orders, key=price)` only calls it |
| A method, through its class or an object | The class has only bases, decorators and metaclasses from the workspace and the standard library, and no library is given the class or an object of it |

A mark of pytest only sets the attribute `pytestmark` of the function and gives the function back.
pytest gets every test, also one without a mark, and looks only at the names, kinds and default values of its parameters (read in the source of pytest 9.2, and the marks also in 5.4 and 7.0).
A mark is refused where code of the workspace reads annotations, where the name `pytest` can mean something else, and in `@pytest.mark.skip(function)`, which gives back that function.
Code that replaces a mark, such as `pytest.mark.skip = register`, is not looked for: see the [limitations](limitations.md#add-type-annotation).
Marks of plugins, such as `@pytest.mark.asyncio`, are refused.

**Code that finds the function by a name that it computes is not looked for**, as with `getattr`, `vars`, `globals`, a frame, `eval` or `exec`.
The program can behave differently when such code also reads the annotations: see the [limitations](limitations.md#add-type-annotation).

## Readers that you vouch for

Much code could read annotations and does nothing with them, such as a decorator that logs, or a library that gets an object of the class.
With `--allow-annotation-readers` (`allowAnnotationReaders`) you say that nothing changes what it does because of the type.
Then `annotations-may-be-read` becomes a warning, `annotation-reader-assumed`, at each reader that the tool would refuse for:

```text
warning [annotation-reader-assumed] (main.py:3:2): the decorator check may read the annotations of total, and do something else when it has them.
```

What the workspace visibly gives this very function, class or module, and that exists to use its types, is still refused:

- `functools.singledispatch`, `singledispatchmethod`, and `register` where the workspace uses one of them (not `atexit.register`);
- `typing.get_type_hints(total)`, `get_annotations(total)`, `total.__annotations__`, and `getattr(total, "__annotations__")`, also for a method of the same name on an object that the tool does not know;
- for [a variable of a class](change-type-annotation.md#why-it-preserves-behavior), `@dataclass`, `NamedTuple` and `TypedDict`.

`inspect.signature(total)` only gives a warning, since most code uses it for the names and default values of the parameters.
So does `typing.get_type_hints` that may get the function through a parameter or a container.

- The option lifts no other refusal, and the refusal names it only where the tool would accept with it.
- Where it was not needed, there is no warning, and the commit message starts with `. r`; otherwise with `! r`, and names the option and the warning.
- Where a function is used as a value and several things in the workspace may read annotations, the warning there names one of them.
- Of the places where a library gets an object of the class, only the first has a warning.
- A type that Python evaluates is still refused in a class whose metaclass may give its names another meaning (`annotation-may-fail`), as that of any class from a library may.
  Quote the type there.

## Imports for the types

A type can need a name that the file does not import.
Give the import with `--type-import` (`typeImports`, a list), once for each statement; the tool guesses none.
With `--type 'price="Money"'` and `--type-import 'from shop import Money'`:

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shop import Money


def total(price: "Money"):
    return price
```

`TYPE_CHECKING` is false while the program runs, so the import never runs, and cannot fail, do something, or make an import cycle.
A block `if TYPE_CHECKING:` that is directly in the module gets the import instead, unless it is on one line.

- **Before Python 3.14, quote the type**, unless Python never evaluates it: in a function, or with `from __future__ import annotations`.
  Otherwise the `def` would fail with a `NameError` (`annotation-may-fail`).
- With `--allow-annotation-readers`, the warning says that evaluating the type fails at the reader.
  Since Python 3.14, reading the annotations evaluates a type that is not quoted, so even `inspect.signature` would fail, and the type is refused.
- An import that the file already has, from the same place, is left out.
- An import must be one statement on one line that binds only names that the types use, and not `import *` (`type-import-not-supported`).
- Its names must be new in the file (`type-import-name-taken`).
- `TYPE_CHECKING` must certainly be that of `typing`, and nothing in the workspace may set it (`type-checking-not-certain`).
  Where the file does not have it, it becomes a new global of the module, so that is refused where a star import, code that gets the module as a value, or code that spells the name could see it.

## Types in a function, a module or a class

**In a function**, Python neither evaluates nor keeps the annotation of a variable or an attribute, so any type whose names are known is accepted there.
At module level it does both, so the type must be certain to evaluate there, and no code of the workspace may read annotations.
In the body of a class, a variable with a type can be a field, as for `@dataclass`, so it is refused.

Names in a type are names of the module, so no variable of a function around it is kept alive or shared.

## Hazards

The [hazards](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md) that adding an annotation can have:

| Hazard | Answer |
| --- | --- |
| H-1 Capture, hiding and overloads | Refused when a function or class around it has the name: [name-of-the-class-body](../tests/cases/add-type-annotation/refusals/name-of-the-class-body/), and when an import for the type would add a name that another file sees: [type-checking-that-a-star-import-takes](../tests/cases/add-type-annotation/refusals/type-checking-that-a-star-import-takes/). |
| H-2 Choices made without a name | Refused for `singledispatch` and any other decorator that is not known: [singledispatch](../tests/cases/add-type-annotation/refusals/singledispatch/). |
| H-7 Order and count | Evaluating the type has no effect: only builtins, standard types, and classes of the workspace without a metaclass of their own. |
| H-15 Failure | Refused where the module itself shows that evaluating the type may fail: [class-defined-later](../tests/cases/add-type-annotation/refusals/class-defined-later/), [type-import-that-python-evaluates](../tests/cases/add-type-annotation/refusals/type-import-that-python-evaluates/). |
| H-18 Attributes and markers tied to a declaration | The annotations are the only attribute that changes: [read-by-get-type-hints](../tests/cases/add-type-annotation/refusals/read-by-get-type-hints/). |
| Others | Nothing moves, and the body stays as it is. |

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is on something else, such as one of several targets, a variable of a loop, a `global` name, or a variable in the body of a class, or a type is given for a parameter that is not there, or for a variable or an attribute before Python 3.6 (`not-annotatable`).
- There is an annotation already (`already-annotated`).
- No type is given, and `-> None` is not certain (`type-not-certain`).
- The type has something else than names, attributes, subscripts, `|`, literals and quoted types, or a name that the module does not have (`type-not-supported`); [give its import](#imports-for-the-types).
- Evaluating it may fail (`annotation-may-fail`).
- An [import for a type](#imports-for-the-types) cannot be added (`type-import-not-supported`, `type-import-name-taken`, `type-checking-not-certain`).
- Something may read it (`annotations-may-be-read`), unless [you vouch for it](#readers-that-you-vouch-for).

See the [limitations](limitations.md#add-type-annotation).

## Command

```shell
riktig-py add-type-annotation --experimental --workspace . --file src/orders.py --selection-pattern 'def (total)' --type price=float --type tax=float --type return=float
```
