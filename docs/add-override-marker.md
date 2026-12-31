# Add Override Marker

Puts `@override` directly above `def` on a method that certainly overrides one of a base class, or, with the cursor on a class name, on every such method of the class.
A type checker then reports a renamed or removed base method, and mypy's `explicit-override` can ask for the marker.

Overriding means that a base class has a member of that name: a `def`, class, or assignment in a workspace class; a member of a standard library class in the project's Python version; or `visit_Name` and the like of `ast.NodeVisitor`.

## Where the marker comes from

In this order:

1. A marker that the file already has above the class, by any name.
1. The import that all other files with a marker share, if it certainly works in this file.
1. `from typing import override`, where every Python that the project accepts is 3.12 or later.
1. `from typing_extensions import override`, where `dependencies` in `pyproject.toml` requires 4.4 or later for every Python of the project.
1. Otherwise it refuses, and shows a module to add by hand, such as `shop/_override.py`, which it then imports in other files:

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import override as override
else:

    def override(method):
        return method
```

A shared project module must only define the marker, and the file must be able to import it however it is run.

## Why it preserves behavior

The decorator gives the same function back, the name certainly means the marker, and the added import only defines things, so it runs nothing else earlier or in another order.

## Hazards

The [hazards](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md), checked by cases under `tests/cases/add-override-marker/`:

| Hazard | Answer |
| --- | --- |
| H-1 Capture, hiding and overloads | Refused when a class or function around the method binds the name, or when the import's name is not new. |
| H-3 Relationships that no reference names | A marker on a method that overrides nothing would be wrong. |
| H-4 Names looked up by convention | Python makes `__init_subclass__` a class method only when it is a function, which it stays. |
| H-5 Binding at run time | Refused for a metaclass with `__prepare__`, also one that it gets by an assignment. |
| H-6 Names in strings | Refused where code looks for the new name on a module. |
| H-14 Initialization of modules | Refused when loading the module gives code a submodule that it had to do without before. Refused when the module of the marker does anything else, or code may see that it is loaded. Refused when a file of the workspace would be loaded in place of a module that `typing` imports, when code asks by another name whether a module is loaded, and when the package may find its modules elsewhere. |
| H-15 Failure | The marker never gets an object other than a function. Refused when the import may fail. Refused when the project shows in another way that it runs before Python 3.12, or does not say. |
| H-18 Attributes and markers tied to a declaration | Refused when the workspace may read the marker. |
| Others | Nothing moves, no expression of the program is evaluated at another time, and the bodies stay as they are. |

## What is refused

A base class that is installed, computed, or may not have the member; a method that overrides nothing; a constructor, private name, property with a setter, or `@overload`; and a marker that is not available, not certain, or may be read.
See [limitations](limitations.md#add-override-marker) for what is not checked.
