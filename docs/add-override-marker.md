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
1. The import that all other files of the project with a marker have, such as `from shop._override import override`, where it [certainly works in this file too](#the-import-that-the-other-files-have).
1. `from typing import override`, where every Python that the project accepts is 3.12 or later, by what it declares, such as with `requires-python`.
   For a project that declares nothing, the Python that is checked counts, unless another file has a marker that is not from `typing`: then older versions seem to matter.
   So does a file that imports `override` from `typing` in a branch or a function, from `typing_extensions` or from a file of the project anywhere, or that has `typing_extensions.override`; a module that only defines a fallback and uses no decorator does not count.
   Versions that the build decides, with `dynamic = ["requires-python"]`, are not known, so the tool refuses.
1. `from typing_extensions import override`, where `dependencies` of `[project]` in `pyproject.toml` has `typing_extensions` with 4.4 or later as its lowest version, and without a condition that some Python of the project does not meet.
   That it is installed is not enough, since mypy installs it too.
1. Otherwise the tool refuses, says why, and shows what to add by hand: one module for the project, such as `shop/_override.py`, and its import in one file.
   From then on, the tool adds that import to the other files.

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

### The import that the other files have

The other files show what the project prefers; that it works here is proven apart from them.

- They all have to import the same name from the same module, under the same name; a relative import and a full name can mean the same.
  Imports under `if TYPE_CHECKING:`, in a `try` or in a function don't count.
  When the files differ, the next rules decide.
- `typing` and `typing_extensions` count only by the next two rules.
  So where the files import `typing_extensions` and only a file of requirements, or an extra for tests, asks for it, the tool refuses.
- A module of the project must only define the marker, on every version of Python that the project accepts: no other imports, and no other code.
  Where any file names `__path__`, which decides where the modules of a package are found, the tool refuses.
- The package that holds it must also hold the file, or be imported at the top of the file already.
  So the package never gets the marker of its tests.
- The file must find it, however it is run.
  A file that may run as a script, because it has a main guard, nothing imports it, or a string in the project has its file name, as in `subprocess.run([sys.executable, "shop/report.py"])`, gets the import only when its imports at the top need the same package already.
- The tool writes a relative import where every file of the package does so, and otherwise the full name; where only the other form certainly works, that one.

## Why it preserves behavior

**The decorator gives the same function back.**
`typing.override` sets an attribute on a new plain function, which cannot fail, and a fallback only returns it.
The tool refuses where the workspace spells the name of that attribute.

**The name means the marker.**
It is certainly bound above the class, no class or function around the method binds it, and no metaclass that the source shows can answer it.

**The import does nothing else.**
`typing` and `typing_extensions` only define things, and the project says that they have the marker.
A module of the project is read, and only defines the marker; nothing else of the project runs earlier or in another order because of it, and no import cycle can come of it.
`typing` and `typing_extensions` import other modules of Python, such as `collections` and `reprlib`: the tool refuses where a file of the project has the name of one and is first on the import path when the file runs, and where a file that uses `sys.modules` names one in a string.
The name is new in the file, and not looked for elsewhere, and neither is the module.

## Hazards

The [hazards](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md), with the cases that check them:

| Hazard | Answer |
| --- | --- |
| H-1 Capture, hiding and overloads | Refused when a class or function around the method binds the name, or when the import's name is not new: [class-that-binds-the-name](../tests/cases/add-override-marker/refusals/class-that-binds-the-name/), [name-that-another-file-gets-from-a-star-import](../tests/cases/add-override-marker/refusals/name-that-another-file-gets-from-a-star-import/). |
| H-3 Relationships that no reference names | A marker on a method that overrides nothing would be wrong: [overrides-nothing](../tests/cases/add-override-marker/refusals/overrides-nothing/), [base-class-by-its-own-subscript](../tests/cases/add-override-marker/refusals/base-class-by-its-own-subscript/). |
| H-4 Names looked up by convention | Python makes `__init_subclass__` a class method only when it is a function, which it stays. |
| H-5 Binding at run time | Refused for a metaclass with `__prepare__`, also one that it gets by an assignment: [metaclass-with-a-mapping-of-its-own](../tests/cases/add-override-marker/refusals/metaclass-with-a-mapping-of-its-own/), [metaclass-that-gets-a-mapping-of-its-own-from-outside](../tests/cases/add-override-marker/refusals/metaclass-that-gets-a-mapping-of-its-own-from-outside/). |
| H-6 Names in strings | Refused where code looks for the new name on a module: [name-that-code-looks-for-on-the-module](../tests/cases/add-override-marker/refusals/name-that-code-looks-for-on-the-module/). |
| H-14 Initialization of modules | Refused when loading the module gives code a submodule that it had to do without before: [submodule-that-the-import-of-typing-extensions-loads](../tests/cases/add-override-marker/refusals/submodule-that-the-import-of-typing-extensions-loads/). Refused when the module of the marker does anything else, or code may see that it is loaded: [marker-of-a-module-that-does-something](../tests/cases/add-override-marker/refusals/marker-of-a-module-that-does-something/), [marker-of-a-module-that-imports-the-file](../tests/cases/add-override-marker/refusals/marker-of-a-module-that-imports-the-file/), [program-that-looks-for-the-module-of-the-marker-on-its-package](../tests/cases/add-override-marker/refusals/program-that-looks-for-the-module-of-the-marker-on-its-package/). Refused when a file of the workspace would be loaded in place of a module that `typing` imports, when code asks by another name whether a module is loaded, and when the package may find its modules elsewhere: [module-of-the-workspace-that-typing-would-load](../tests/cases/add-override-marker/refusals/module-of-the-workspace-that-typing-would-load/), [program-that-asks-by-another-name-whether-a-module-is-loaded](../tests/cases/add-override-marker/refusals/program-that-asks-by-another-name-whether-a-module-is-loaded/), [package-of-the-marker-that-changes-its-path](../tests/cases/add-override-marker/refusals/package-of-the-marker-that-changes-its-path/). |
| H-15 Failure | The marker never gets an object other than a function: [decorator-whose-result-accepts-no-attribute](../tests/cases/add-override-marker/forms/decorator-whose-result-accepts-no-attribute/). Refused when the import may fail: [no-marker-and-python-3-11](../tests/cases/add-override-marker/refusals/no-marker-and-python-3-11/), [typing-extensions-that-may-be-too-old](../tests/cases/add-override-marker/refusals/typing-extensions-that-may-be-too-old/), [marker-of-the-tests-in-the-package](../tests/cases/add-override-marker/refusals/marker-of-the-tests-in-the-package/), [marker-of-the-package-in-a-module-of-a-script](../tests/cases/add-override-marker/refusals/marker-of-the-package-in-a-module-of-a-script/), [marker-of-the-package-in-a-file-that-code-runs-by-its-path](../tests/cases/add-override-marker/refusals/marker-of-the-package-in-a-file-that-code-runs-by-its-path/). Refused when the project shows in another way that it runs before Python 3.12, or does not say: [no-version-is-declared-and-another-file-falls-back](../tests/cases/add-override-marker/refusals/no-version-is-declared-and-another-file-falls-back/), [no-version-is-declared-and-another-file-has-the-marker-of-typing-extensions-as-an-attribute](../tests/cases/add-override-marker/refusals/no-version-is-declared-and-another-file-has-the-marker-of-typing-extensions-as-an-attribute/), [version-that-the-project-computes](../tests/cases/add-override-marker/refusals/version-that-the-project-computes/), [version-in-setup-cfg-with-a-dash](../tests/cases/add-override-marker/refusals/version-in-setup-cfg-with-a-dash/). |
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
