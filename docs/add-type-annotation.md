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
- No import is added, and never `from __future__ import annotations`, which would change the other annotations of the file.

## Why it preserves behavior

An annotation can be seen in two ways.

**Python evaluates it** when it runs the `def`, before Python 3.14 and without `from __future__ import annotations`.
Then every name in the type must certainly be a builtin, or a global that is bound before, once and for good.
For a `def` or a variable directly in the body of the module, it is enough that a statement above it always binds the name, and that nothing changes or deletes it: the body runs from the top and stops at the first exception, so what an import cycle or a function runs earlier does not matter.
The tool also evaluates the type itself, with the real objects of the standard library, on the project's Python version, so `int | None` is refused on Python 3.9.
A quoted type is not evaluated.
Any code of the workspace that may change the globals of a module without naming it, such as `function.__globals__`, `frame.f_globals` or `sys.modules[name].__dict__`, refuses a type that is evaluated, unless it only looks one up.
A string such as `"__globals__"` counts too, unless it is only compared.
`json.dumps(order, default=lambda one: one.__dict__)` does not count: the encoder of the standard library only iterates over the items of that dict, and does not keep it.
With `cls=`, which can do anything, it does.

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
A mark is refused where code of the workspace reads annotations, or may replace the marks, and in `@pytest.mark.skip(function)`, which gives back that function.
Marks of plugins, such as `@pytest.mark.asyncio`, are refused.

**Code that finds the function by a name that it computes is not looked for**, as with `getattr`, `vars`, `globals`, a frame, `eval` or `exec`.
The program can behave differently when such code also reads the annotations: see the [limitations](limitations.md#add-type-annotation).

**In a function**, Python neither evaluates nor keeps the annotation of a variable or an attribute, so any type whose names are known is accepted there.
At module level it does both, so the type must be certain to evaluate there, and no code of the workspace may read annotations.
In the body of a class, a variable with a type can be a field, as for `@dataclass`, so it is refused.

Names in a type are names of the module, so no variable of a function around it is kept alive or shared.

## Hazards

The [hazards](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md) that adding an annotation can have:

| Hazard | Answer |
| --- | --- |
| H-1 Capture, hiding and overloads | Refused when a function or class around it has the name: [name-of-the-class-body](../tests/cases/add-type-annotation/refusals/name-of-the-class-body/). |
| H-2 Choices made without a name | Refused for `singledispatch` and any other decorator that is not known: [singledispatch](../tests/cases/add-type-annotation/refusals/singledispatch/). |
| H-7 Order and count | Evaluating the type has no effect: only builtins, standard types, and classes of the workspace without a metaclass of their own. |
| H-15 Failure | Refused where evaluating the type may fail: [class-defined-later](../tests/cases/add-type-annotation/refusals/class-defined-later/). |
| H-18 Attributes and markers tied to a declaration | The annotations are the only attribute that changes: [read-by-get-type-hints](../tests/cases/add-type-annotation/refusals/read-by-get-type-hints/). |
| Others | Nothing moves, and the body stays as it is. |

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is on something else, such as one of several targets, a variable of a loop, a `global` name, or a variable in the body of a class, or a type is given for a parameter that is not there, or for a variable or an attribute before Python 3.6 (`not-annotatable`).
- There is an annotation already (`already-annotated`).
- No type is given, and `-> None` is not certain (`type-not-certain`).
- The type has something else than names, attributes, subscripts, `|`, literals and quoted types, or a name that the module does not have (`type-not-supported`).
- Evaluating it may fail (`annotation-may-fail`).
- Something may read it (`annotations-may-be-read`).

See the [limitations](limitations.md#add-type-annotation).

## Command

```shell
riktig-py add-type-annotation --experimental --workspace . --file src/orders.py --selection-pattern 'def (total)' --type price=float --type tax=float --type return=float
```
