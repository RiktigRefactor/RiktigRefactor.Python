# Add Type Annotation

Adds the types that you give to a function's parameters and return value, or to a variable or attribute, and proves that the program runs the same, within its [limitations](limitations.md#add-type-annotation).
**It makes no claim that a type is right**; run a type checker.

The cursor is on a parameter, a function name (the return type), or an assignment target, and `--type` gives the type; several go as `--type price=float --type return=float`.
Without `--type`, a function that certainly returns nothing gets `-> None`; no other type is guessed.
`from __future__ import annotations` is never added.

## Why it preserves behavior

**Python evaluates the annotation** when the `def` runs, before 3.14 and without `from __future__ import annotations`.
Then every name must be a builtin, or a global that the module certainly binds before, and evaluating the type on the project's Python must not fail (so `int | None` is refused on 3.9).
A quoted type is not evaluated.

**Something may read it**, as `typing.get_type_hints`, `inspect.signature`, `singledispatch`, `@dataclass`, and frameworks do.
So it is refused unless each way to get the function is harmless:

| Way | Accepted |
| --- | --- |
| A decorator | Only standard ones known not to look, and pytest's own marks |
| The function used as a value | Only when the workspace imports only itself and the standard library, and nothing reads annotations; `sorted(orders, key=price)` only calls it |
| A method, through its class or an object | Only workspace and standard bases, decorators and metaclasses, and no library gets the class or an object |

Code that finds the function by a computed name, or that deletes a type's name in a hidden way, is not looked for: see the [limitations](limitations.md#add-type-annotation).

## Readers that you vouch for

With `--allow-annotation-readers` you say that no reader changes what it does because of the type; each gets the warning `annotation-reader-assumed`.
Readers that exist to use this function's types are still refused: `singledispatch` and `register`, `get_type_hints`, `get_annotations` or `__annotations__` on it, and `@dataclass`, `NamedTuple` and `TypedDict` for a class variable.
`inspect.signature` only warns.
The option lifts no other refusal, and the commit message is `! r` when it was needed.
A class from a library may have a metaclass that changes what names mean, so quote the type there.

## Imports for the types

`--type-import 'from shop import Money'` (repeatable) adds the import under `if TYPE_CHECKING:`, so it never runs.

- Before Python 3.14, quote a type that Python evaluates, or the `def` would raise `NameError`.
- With readers, evaluating it fails at the reader, so since 3.14 it must be quoted or is refused.
- An import is one statement on one line, not `*`, that binds only new names that the types use.
- `TYPE_CHECKING` must certainly be `typing`'s, and as a new global, unseen by others.

## Types in a function, a module or a class

In a function, the annotation of a variable or attribute is never evaluated or kept, so any type with known names is accepted.
At module level it is both, so the type must evaluate there and nothing may read annotations.
A variable in a class body can be a field, so it is refused.

## Hazards

The [hazards](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md) of adding an annotation, checked by cases under `tests/cases/add-type-annotation/`:

| Hazard | Answer |
| --- | --- |
| H-1 Capture, hiding and overloads | Refused when a function or class around it has the name: [name-of-the-class-body](../tests/cases/add-type-annotation/refusals/name-of-the-class-body/), and when an import for the type would add a name that another file sees. |
| H-2 Choices made without a name | Refused for `singledispatch` and any other decorator that is not known. |
| H-7 Order and count | Evaluating the type has no effect: only builtins, standard types, and classes of the workspace without a metaclass of their own. |
| H-15 Failure | Refused where the module itself shows that evaluating the type may fail. |
| H-18 Attributes and markers tied to a declaration | The annotations are the only attribute that changes. |
| Others | Nothing moves, and the body stays as it is. |

## What is refused

A cursor on something else (several targets, a loop variable, a `global` name, a class variable), a variable annotation before Python 3.6, an existing annotation, a type with anything but names, attributes, subscripts, `|`, and literals, or one that may fail to evaluate or be read.
