# Extract Method

Moves a selected expression, or whole statements of one block, into a new module function, and calls it there.
The selection, its checks, and what is passed and returned are those of [Extract Non-capturing Lambda / IIFE](extract-iife.md); only the function's name and place differ.

```python
def invoice(subtotal, rate):
    tax = subtotal * rate
    return subtotal + tax
```

With `subtotal * rate` selected:

```python
def compute_tax(subtotal, rate):
    return subtotal * rate


def invoice(subtotal, rate):
    tax = compute_tax(subtotal, rate)
    return subtotal + tax
```

A condition such as `a and b` in an `if` is accepted when [testing twice cannot be seen](extract-variable.md#naming-a-condition), or with `--allow-repeated-truth-tests`.

## Where the function goes

The function is a top-level `def`, also for a selection in a method, where `self` is passed like any variable.
It goes just before the top-level statement that holds the selection, above that statement's comments, after any `#!` and encoding lines.
It has no annotations or type parameters, so a selection that uses a type parameter is refused.

## The name

`--new-name` must be new to the module in every way the tool can see; the tool never picks another.

- An NFKC identifier that is not a keyword, soft keyword, dunder, or builtin.
- Not used anywhere in the file, read from the module by another file, a submodule (any entry of the package's directory, or any name where the workspace mentions `__path__`), or looked up by unittest or a build file.
- Not bound by a [star import](#star-imports).
- Nothing can reach it by its spelling: through the module's namespace, frames, `eval`, a module used as a value, a string, a doctest, or pickle data.

## Star imports

The module's own `from other import *` is accepted only when `other` is certainly a workspace module that does not bind the name.
Another module's star import of this one is accepted only when it certainly leaves the name out, by a leading underscore without `__all__`, or by a literal `__all__` that [nothing else changes](rename.md#star-imports).

## Checks after the edit

Besides those of Extract IIFE: every other name binds as before, the new function has no free variables, and putting the selection back gives the original syntax tree.

## Why behavior is preserved

This is the specification's [safety argument](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-method.md#safety-argument).
The selection behaves the same in a function that captures nothing, [as for Extract IIFE](extract-iife.md#why-behavior-is-preserved).
At module level it finds the same globals and builtins; the function is defined before any call runs, and defining it only binds a name that nothing else can see.

*Assumptions:* those of Extract IIFE, and the [limitations](limitations.md#extract-method).

## Hazards

For the selection itself, [hazards.md](hazards.md) answers, and its cases [also run](../tests/test_extract_method_on_extract_iife_cases.py) through Extract Method.
This table answers for the name and the new place.

| Hazard | Extract Method |
|---|---|
| [H-1](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-1-capture-hiding-and-overloads) Capture, hiding and overloads | Refused when the file uses the name, a builtin has it, or a star import can bind it: [name-is-a-global](../tests/cases/extract-method/refusals/name-is-a-global/). Also where only the selection binds a local that the function reads, or only unreachable code reads a variable. |
| [H-2](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-2-choices-made-without-a-name) Choices made without a name | Preserved: the same operations run, and the call is of a plain name: [method-call-on-self](../tests/cases/extract-method/expression/method-call-on-self/). |
| [H-3](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-3-relationships-that-no-reference-names) Relationships that no reference names | Cannot arise for the function, which is no class member. Refused where a name of a class could be meant: [name-is-a-method](../tests/cases/extract-method/refusals/name-is-a-method/). |
| [H-4](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-4-names-the-language-or-runtime-looks-up-by-convention) Names the language or runtime looks up by convention | Refused for dunder names and names that unittest or build files look up: [name-is-a-dunder](../tests/cases/extract-method/refusals/name-is-a-dunder/). Names that pytest looks up are a [limitation](limitations.md#references-outside-the-program). |
| [H-5](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-5-binding-at-run-time) Binding at run time | Refused where code may read or set the name on the module: [name-is-read-as-an-attribute-of-the-module](../tests/cases/extract-method/refusals/name-is-read-as-an-attribute-of-the-module/). Listing the module's names is a [limitation](limitations.md#extract-method). |
| [H-6](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-6-names-in-strings) Names in strings | Refused where a string may name it: [name-is-read-through-getattr](../tests/cases/extract-method/refusals/name-is-read-through-getattr/). A computed name is a [limitation](limitations.md#extract-method). |
| [H-7](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-7-order-and-count) Order and count | Preserved: the call is where the selection was, with plain variables as arguments: [evaluation-order-is-unchanged](../tests/cases/extract-method/expression/evaluation-order-is-unchanged/). Refused where a condition tested by jumping would be tested again, and for a `return` that is not at the end of the function. |
| [H-8](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-8-arguments-that-are-not-always-evaluated) Arguments that are not always evaluated | Preserved: the selection is a whole operand or statements: [conditional-expression](../tests/cases/extract-method/expression/conditional-expression/). Refused where a variable may be unassigned, also after a `with` that may suppress an exception (builtin `open` cannot). |
| [H-9](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-9-constants) Constants | Limitation: a [compiler warning](limitations.md#what-a-program-can-observe-about-itself) on a literal goes away. Refused where a string would stop or start being a docstring. |
| [H-10](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-10-arithmetic-context) Arithmetic context | Cannot arise: Python has no arithmetic context that depends on where code is. A `from __future__` import holds for the whole file. |
| [H-11](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-11-copies-of-values) Copies of values | Preserved: arguments are the same objects: [only-reads-and-mutates](../tests/cases/extract-method/statements/only-reads-and-mutates/). Refused where another function could see a stale copy. |
| [H-12](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-12-identity-of-objects-and-functions) Identity of objects and functions | Preserved: one function object, and the selection's objects are created as before: [decorated-function-in-selection](../tests/cases/extract-method/statements/decorated-function-in-selection/). Refused where a `def` or class that the selection defines is used outside it. Identity of equal literals is [not preserved](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/limitations.md#object-identity-of-equal-literals). |
| [H-13](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-13-lifetime) Lifetime | Limitation: the new global can be gone for [code that runs while Python exits](limitations.md#what-a-program-can-observe-about-itself). Otherwise as for [Extract IIFE](extract-iife.md#objects-that-clean-up-when-they-are-freed). |
| [H-14](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-14-initialization-of-the-types-or-modules-involved) Initialization of the types or modules involved | Preserved: the function is defined before the statement that holds the selection, so code that runs while a class or a decorated function is being defined finds it: [decorator-calls-the-function-while-it-is-defined](../tests/cases/extract-method/placement/decorator-calls-the-function-while-it-is-defined/). No import is added. |
| [H-15](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-15-failure) Failure | Preserved: an exception leaves the function as it left the selection: [exception-propagates-unchanged](../tests/cases/extract-method/statements/exception-propagates-unchanged/). Refused where a write would be lost that something could see. The extra traceback frame is a [limitation](limitations.md#what-a-program-can-observe-about-itself). |
| [H-16](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-16-suspension-and-concurrency) Suspension and concurrency | Refused: the selection cannot suspend: [await-expression](../tests/cases/extract-method/refusals/await-expression/). Preserved in a coroutine or generator when the selection does not. |
| [H-17](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-17-access-linkage-and-scope-of-the-new-place) Access, linkage and scope of the new place | Refused where the selection needs its place: no enclosing function, a private name of a class, `super()`, or `locals()`: [module-level-expression](../tests/cases/extract-method/refusals/module-level-expression/). Preserved in the body of a generic function or of a method of a generic class when the selection uses none of the type parameters, which the new function could not see; refused where it uses one, or is in a bound or default of one. Preserved from a method of a nested class and from a local function. |
| [H-18](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-18-attributes-and-markers-tied-to-a-declaration) Attributes and markers tied to a declaration | Preserved: decorators stay on the enclosing function, and the new function has none: [static-method](../tests/cases/extract-method/methods/static-method/). The comments above the enclosing function stay with it, and the first lines of the file stay first. |
| [H-19](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-19-code-the-tool-does-not-see-in-this-configuration) Code the tool does not see in this configuration | Refused when a file of the workspace does not parse, for a name in code that never runs, and where code that the tool does not analyze spells the name: [name-is-in-code-that-never-runs](../tests/cases/extract-method/refusals/name-is-in-code-that-never-runs/). Python has no conditional compilation. Code outside the workspace, another Python that the program starts, and files that are not Python source are a [limitation](limitations.md#extract-method). |
| [H-20](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/behavior-change-hazards.md#h-20-where-code-runs-seen-from-inside) Where code runs, seen from inside | Refused where the selection looks at its own function or caller: [zero-argument-super](../tests/cases/extract-method/refusals/zero-argument-super/). `__name__` and `__file__` are the module's, which is the same. The frame, and what `warnings` and `logging` take from it, is a [limitation](limitations.md#what-a-program-can-observe-about-itself), and so are the `__qualname__` of a function or class that the selection defines, also one that it returns, a list of the names of the module, which shows the new function, and the code object of the enclosing function, which calls the new function and fails with other globals ([limitations](limitations.md#extract-method)). |

## Refusals

Everything that [Extract IIFE refuses](extract-iife.md#refusals) inside a function, and also:

- a selection that is not inside a function or lambda;
- a name that fails the rules above;
- a private name such as `__total` in a class, which module level does not mangle;
- statements that start with a string, which would become a docstring;
- a statement that does not start its line, or continues one after a backslash.
