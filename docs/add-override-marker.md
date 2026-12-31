# Add Override Marker

Puts `@override` on a method that certainly overrides one of a base class, or on every such method of a class.
From then on, a type checker reports an error when the base method is renamed or removed, and mypy can ask for the marker everywhere with `explicit-override`.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/add-override-marker.md).

## Before

```python
class Rounded(Price):
    @property
    def total(self):
        return round(self.amount)
```

## After

```python
from typing import override


class Rounded(Price):
    @property
    @override
    def total(self):
        return round(self.amount)
```

- With the cursor on the name of a method, that method gets the marker.
- With the cursor on the name of a class, every method directly in it that overrides something gets it, or the tool refuses.
  Constructors, private names, declarations with `@overload`, and methods that certainly override nothing stay as they are.
- The marker goes directly above `def`, below every other decorator, where it gets a plain function.

## What counts as overriding

A base class, direct or not, has a member of that name:

- A class of the workspace: a `def`, a class or an assignment in its body.
- A class of the standard library, and `object`, as they are in the project's Python version.
- `visit_Name` and the like in a subclass of `ast.NodeVisitor`, where `ast` has such a node.

What the source says decides, and not what a program could do to a class while it runs.

## Where the marker comes from

In this order:

1. A marker that the file has above the class, by any name, such as from a module of the project, or `typing.override` where the file has `import typing`.
1. `from typing import override`, where every Python that the project accepts is 3.12 or later, by what it declares, such as with `requires-python`.
   For a project that declares nothing, the Python that is checked counts.
1. `from typing_extensions import override`, where `dependencies` of `[project]` in `pyproject.toml` has `typing_extensions` with 4.4 or later as its lowest version, and without a condition that some Python of the project does not meet.
   That it is installed is not enough, since mypy installs it too.
1. Otherwise the tool refuses, and shows what to add by hand: one module for the project, such as `shop/_override.py`, and its import in the file.

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import override as override
else:

    def override(method):
        return method
```

This module needs no package at run time, and mypy, pyright, pyrefly and ty all recognize the marker.
Branches with `try` and `except ImportError:`, or for `sys.version_info`, are recognized too.

mypy asks for markers from version 1.5 on, and only with `explicit-override` turned on, which `--strict` does not do.

## Why it preserves behavior

**The decorator gives the same function back.**
`typing.override` sets an attribute on a new plain function, which cannot fail, and a fallback only returns it.
The tool refuses where the workspace spells the name of that attribute.

**The name means the marker.**
It is certainly bound above the class, no class or function around the method binds it, and no metaclass that the source shows can answer it.

**The import does nothing else.**
`typing` and `typing_extensions` only define things; the project says that they have the marker; and its name is new in the file, and not looked for elsewhere.

## Hazards

The [hazards](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md), with the cases that check them:

| Hazard | Answer |
| --- | --- |
| H-1 Capture, hiding and overloads | Refused when a class or function around the method binds the name, or when the import's name is not new: [class-that-binds-the-name](../tests/cases/add-override-marker/refusals/class-that-binds-the-name/), [name-that-another-file-gets-from-a-star-import](../tests/cases/add-override-marker/refusals/name-that-another-file-gets-from-a-star-import/). |
| H-3 Relationships that no reference names | A marker on a method that overrides nothing would be wrong: [overrides-nothing](../tests/cases/add-override-marker/refusals/overrides-nothing/), [base-class-by-its-own-subscript](../tests/cases/add-override-marker/refusals/base-class-by-its-own-subscript/). |
| H-4 Names looked up by convention | Python makes `__init_subclass__` a class method only when it is a function, which it stays. |
| H-5 Binding at run time | Refused for a metaclass with `__prepare__`: [metaclass-with-a-mapping-of-its-own](../tests/cases/add-override-marker/refusals/metaclass-with-a-mapping-of-its-own/). |
| H-6 Names in strings | Refused where code looks for the new name on a module: [name-that-code-looks-for-on-the-module](../tests/cases/add-override-marker/refusals/name-that-code-looks-for-on-the-module/). |
| H-14 Initialization of modules | Refused when loading the module gives code a submodule that it had to do without before: [submodule-that-the-import-of-typing-extensions-loads](../tests/cases/add-override-marker/refusals/submodule-that-the-import-of-typing-extensions-loads/). |
| H-15 Failure | The marker never gets an object other than a function: [decorator-whose-result-accepts-no-attribute](../tests/cases/add-override-marker/forms/decorator-whose-result-accepts-no-attribute/). Refused when the import may fail: [no-marker-and-python-3-11](../tests/cases/add-override-marker/refusals/no-marker-and-python-3-11/), [typing-extensions-that-may-be-too-old](../tests/cases/add-override-marker/refusals/typing-extensions-that-may-be-too-old/). |
| H-18 Attributes and markers tied to a declaration | Refused when the workspace may read the marker: [marker-that-is-read](../tests/cases/add-override-marker/refusals/marker-that-is-read/). |
| Others | Nothing moves, no expression of the program is evaluated at another time, and the bodies stay as they are. |

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes, and [limitations.md](limitations.md#add-override-marker) for what is not checked.

- The base class is from an installed package, is computed, or may not have the member (`base-not-known`).
- The method overrides nothing (`overrides-nothing`).
- A constructor, a private name, a property with a setter, or a declaration with `@overload` (`override-not-supported`).
- There is no marker, or it is not certain (`marker-not-available`, `marker-not-certain`, `marker-may-be-read`).

## Command

```shell
riktig-py add-override-marker --experimental --workspace . --file src/shop/prices.py --selection-pattern 'class (Rounded)'
```
