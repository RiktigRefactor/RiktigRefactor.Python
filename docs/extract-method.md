# Extract Method

Extract Method moves a selected expression, or whole statements of one block, into a new function of the module, and calls that function where the selection was.
It is [Extract Non-capturing Lambda / IIFE](extract-iife.md) with a name and a new home: the selection, its checks, and what is passed and returned are the same, and only the place of the function differs.
The specification's page is [extract-method.md](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-method.md).

An expression becomes the returned value:

```python
# Before
def invoice(subtotal, rate):
    tax = subtotal * rate
    return subtotal + tax

# After
def compute_tax(subtotal, rate):
    return subtotal * rate

def invoice(subtotal, rate):
    tax = compute_tax(subtotal, rate)
    return subtotal + tax
```

Statements become the body, and the variables they assign come back in a tuple:

```python
# Before
def area_and_perimeter(width, height):
    area = width * height
    perimeter = 2 * (width + height)
    return area, perimeter

# After
def extracted(width, height):
    area = width * height
    perimeter = 2 * (width + height)
    return area, perimeter

def area_and_perimeter(width, height):
    area, perimeter = extracted(width, height)
    return area, perimeter
```

## Where the function goes

- The new function is a `def` at the top level of the module, also when the selection is in a method: `self` or `cls` is passed like any other variable, so a subclass cannot override the function and it is not an attribute of the class.
- It is inserted just before the top-level statement that holds the selection, above the comments directly above that statement, and one empty line follows it.
  A statement that does not start its line, or continues the line before it after a backslash (`x = 1; \` and then `f = lambda ...`), is refused, since there is no line before it for the `def`.
  A decorator, or the body of a class, can call the enclosing function while that statement still runs, so the function cannot go after it.
- A `#!` line and an encoding declaration stay on the first two lines of the file.
- The body is indented by four spaces, or by a tab when the selection is indented with tabs, with its lines otherwise as they were; lines inside a multi-line string are not changed.
- The tool does not add blank lines to match a style guide, and does not run a formatter.

## The name

`--new-name` (`newName` in a batch) is the name of the function, and it must be new to the module in every way the tool can see:

- it is an identifier in the normal form that Python compares names in (NFKC), and not a keyword or a soft keyword (`match`, `case`, `type`, `_`), and not a dunder name;
- no builtin has the name;
- the file does not use the name at all: as a variable of any scope, a parameter, an attribute, a keyword of a call, an import, or in code that never runs;
- no file reads the name from the module, as `module.name` or `from module import name`, in any spelling that Python reads as the name (`module.ｎame`), and no submodule of the package has it;
- no star import can bind it, in either direction (see below);
- unittest and pytest do not find functions by that name (`load_tests`, `setUpModule`, `setup_module`, `test_*`, `pytest_*` hooks), in any file, since pytest collects any file that its command line names, and no build file names it with the module, as an entry point does;
- nothing can reach it by its spelling: `globals()`, `vars(module)`, `getattr(module, "name")` and its relatives, `eval` and `exec`, frames, `import __main__`, a string with a path to it, a module object used as a value, a string with the name of the module where a string or an attribute spells the name (`typing.ForwardRef("tax", module="prices")`), a string that spells both the module and the name, as pickle data does, a string of the file that reads as code spelling the name, as a string annotation does, a string of another file that reads as code spelling the name other than as the whole string (`"sys.modules['prices'].tax"`), or code that the tool does not analyze and that spells the name: a doctest anywhere, code in a string that a library runs, or a script without a suffix.
  Code that only lists the names of the module, or reaches a code object, is a [limitation](limitations.md#extract-method).

The tool refuses rather than choose another name.

## Star imports

A star import copies the names of a module that it finds when it runs, so a new name can appear in another module, or replace one there.

- The module of the selection has `from other import *`: accepted only when `other` is a module of the workspace that the tool can see does not bind the name, and the import means that file: `other` is not a name of the standard library, which Python finds before an installed package or `src`, and no other file of the workspace has the name where the directory of a script or a change to the import path puts it first.
- Another module has `from module import *`: accepted only when the star import leaves the name out, because the name starts with an underscore and the file does not mention `__all__`, or because the file assigns `__all__` once, a list or tuple of string literals that does not hold the name, and nothing else can set it.

## Checks after the edit

Besides the checks of Extract Non-capturing Lambda / IIFE:

1. the edited file compiles, and every name outside the edited text still binds to the same symbol, so no existing name now means the new function;
2. the name at the call binds to the new function, and the new function has no free variables, in the tool's binding model and in CPython's `symtable`;
3. the code inside the function is the selected code, node by node, and each name in it means what it meant, where a variable that became a parameter means that parameter;
4. taking the new `def` out again, and putting the selection back in place of the call, gives the syntax tree of the original file.

## Why behavior is preserved

This is the specification's [safety argument](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-method.md#safety-argument) for Python.

1. *The selection behaves the same in a function that captures nothing.*
   This is the argument of [Extract Non-capturing Lambda / IIFE](extract-iife.md#why-behavior-is-preserved), whose analysis this refactoring runs unchanged.
1. *It behaves the same at module level.*
   The function has no free variables, so nothing of the enclosing functions is missing.
   Globals and builtins are looked up in the same module, at the same time: when the call runs.
   A class body's private names are refused, and `super()` and `__class__` are refused already.
1. *The function exists when the call runs.*
   Its `def` runs before the top-level statement that holds the call starts, and nothing in the file assigns or deletes the name.
1. *Defining it changes nothing else.*
   The `def` only binds a name, and no code of the workspace can read or write that name by its spelling, by the rules above.

*Assumptions:* those of Extract Non-capturing Lambda / IIFE; code outside the workspace does not use the name; nothing reads a name of the module that it computes at run time, lists the names of the module, or reads the source or the code object of a function ([limitations](limitations.md#extract-method)).

## Hazards

The specification's [hazards.md](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md) lists the ways a refactoring can change behavior.
For what the selection itself does, the answers are those of Extract Non-capturing Lambda / IIFE in [hazards.md](hazards.md), whose cases also run through Extract Method in [test_extract_method_on_extract_iife_cases.py](../tests/test_extract_method_on_extract_iife_cases.py).
This table answers each hazard for what the name and the new place add.

| Hazard | Extract Method |
|---|---|
| [H-1](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-1-capture-hiding-and-overloads) Capture, hiding and overloads | Refused when the file uses the name anywhere, a builtin has it, or a star import can bind it: [name-is-a-local-around-the-call](../tests/cases/extract-method/refusals/name-is-a-local-around-the-call/), [name-is-a-global](../tests/cases/extract-method/refusals/name-is-a-global/), [name-is-a-builtin](../tests/cases/extract-method/refusals/name-is-a-builtin/), [name-is-a-local-of-another-function](../tests/cases/extract-method/refusals/name-is-a-local-of-another-function/), [name-is-in-code-that-never-runs](../tests/cases/extract-method/refusals/name-is-in-code-that-never-runs/), [own-star-import-binds-the-name](../tests/cases/extract-method/refusals/own-star-import-binds-the-name/), also where the star import may mean another file than the one the tool reads: [star-import-of-a-module-shadowed-in-the-directory-of-a-script](../tests/cases/extract-method/refusals/star-import-of-a-module-shadowed-in-the-directory-of-a-script/), [star-import-of-a-standard-module-with-the-name-of-a-file](../tests/cases/extract-method/refusals/star-import-of-a-standard-module-with-the-name-of-a-file/). Refused where only the selection binds a local variable that the rest of the function reads: [selection-holds-the-only-binding-of-a-local-variable](../tests/cases/extract-method/refusals/selection-holds-the-only-binding-of-a-local-variable/), also where that binding is an annotation and a nested function or class assigns the variable after `nonlocal`: [annotation-is-the-only-binding-of-a-variable-a-nested-function-writes](../tests/cases/extract-method/refusals/annotation-is-the-only-binding-of-a-variable-a-nested-function-writes/), [annotation-is-the-only-binding-of-a-variable-a-nested-class-writes](../tests/cases/extract-method/refusals/annotation-is-the-only-binding-of-a-variable-a-nested-class-writes/). Preserved for the names in the selection, which mean the same in the new function: [local-shadowing-a-builtin-is-passed](../tests/cases/extract-method/expression/local-shadowing-a-builtin-is-passed/), [global-and-builtin-are-looked-up-in-the-same-module](../tests/cases/extract-method/expression/global-and-builtin-are-looked-up-in-the-same-module/). Python has no overloads. |
| [H-2](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-2-choices-made-without-a-name) Choices made without a name | Preserved: the same operations run on the same objects, and the call of the new function is a call of a plain name: [method-call-on-self](../tests/cases/extract-method/expression/method-call-on-self/). |
| [H-3](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-3-relationships-that-no-reference-names) Relationships that no reference names | Cannot arise for the function: it is not a member of a class, so it overrides nothing and nothing overrides it: [subclass-cannot-override-the-new-function](../tests/cases/extract-method/methods/subclass-cannot-override-the-new-function/). Refused where a name of the class could be meant: [name-is-a-method](../tests/cases/extract-method/refusals/name-is-a-method/), [name-is-used-in-a-nested-class](../tests/cases/extract-method/refusals/name-is-used-in-a-nested-class/). |
| [H-4](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-4-names-the-language-or-runtime-looks-up-by-convention) Names the language or runtime looks up by convention | Refused for dunder names, the names unittest and pytest look up, and names in build files: [name-is-a-dunder](../tests/cases/extract-method/refusals/name-is-a-dunder/), [name-is-a-hook-of-unittest](../tests/cases/extract-method/refusals/name-is-a-hook-of-unittest/), [name-is-a-test-that-pytest-would-collect](../tests/cases/extract-method/refusals/name-is-a-test-that-pytest-would-collect/), also in a file that only pytest's command line names: [name-is-a-hook-of-pytest-in-a-file-of-any-name](../tests/cases/extract-method/refusals/name-is-a-hook-of-pytest-in-a-file-of-any-name/). |
| [H-5](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-5-binding-at-run-time) Binding at run time | Refused where code reads or sets the name on the module at run time, or may: [name-is-read-as-an-attribute-of-the-module](../tests/cases/extract-method/refusals/name-is-read-as-an-attribute-of-the-module/), [name-is-imported-from-the-module-by-another-file](../tests/cases/extract-method/refusals/name-is-imported-from-the-module-by-another-file/), [name-is-read-from-the-module-in-another-spelling](../tests/cases/extract-method/refusals/name-is-read-from-the-module-in-another-spelling/), [name-is-a-global-read-before-it-may-exist](../tests/cases/extract-method/refusals/name-is-a-global-read-before-it-may-exist/), [name-is-set-on-the-module-by-another-file](../tests/cases/extract-method/refusals/name-is-set-on-the-module-by-another-file/), [name-is-read-through-globals](../tests/cases/extract-method/refusals/name-is-read-through-globals/), [name-is-read-through-main](../tests/cases/extract-method/refusals/name-is-read-through-main/), [another-module-star-imports-the-name](../tests/cases/extract-method/refusals/another-module-star-imports-the-name/), [name-is-a-submodule-of-the-package](../tests/cases/extract-method/refusals/name-is-a-submodule-of-the-package/). Code that lists the names of the module, such as `vars()` of a module object that the tool does not follow, is a [limitation](limitations.md#extract-method): [limitation-module-is-found-among-the-values-of-globals](../tests/cases/extract-method/expression/limitation-module-is-found-among-the-values-of-globals/). Preserved where a star import provably leaves the name out: [dunder-all-does-not-list-the-name](../tests/cases/extract-method/star-imports/dunder-all-does-not-list-the-name/), [star-imported-module-keeps-an-underscore-name-to-itself](../tests/cases/extract-method/star-imports/star-imported-module-keeps-an-underscore-name-to-itself/), [own-star-import-of-a-module-without-the-name](../tests/cases/extract-method/star-imports/own-star-import-of-a-module-without-the-name/). |
| [H-6](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-6-names-in-strings) Names in strings | Refused: [name-is-read-through-getattr](../tests/cases/extract-method/refusals/name-is-read-through-getattr/), [name-is-in-a-string-annotation](../tests/cases/extract-method/refusals/name-is-in-a-string-annotation/), [name-is-a-string-in-a-string-annotation](../tests/cases/extract-method/refusals/name-is-a-string-in-a-string-annotation/), [name-is-spelled-by-code-in-a-string-of-another-file](../tests/cases/extract-method/refusals/name-is-spelled-by-code-in-a-string-of-another-file/), [name-is-read-through-a-forward-reference-to-the-module](../tests/cases/extract-method/refusals/name-is-read-through-a-forward-reference-to-the-module/), [name-is-spelled-with-the-module-in-pickle-data](../tests/cases/extract-method/refusals/name-is-spelled-with-the-module-in-pickle-data/), [name-is-in-code-that-a-variable-gives-to-another-python](../tests/cases/extract-method/refusals/name-is-in-code-that-a-variable-gives-to-another-python/), [name-is-in-code-that-another-python-reads-from-its-input](../tests/cases/extract-method/refusals/name-is-in-code-that-another-python-reads-from-its-input/), [dunder-all-lists-the-name](../tests/cases/extract-method/refusals/dunder-all-lists-the-name/). So is a string that names an attribute reaching globals or frames, such as `getattr(work, '__globals__')`: [name-is-reached-through-the-globals-of-a-function-by-a-string](../tests/cases/extract-method/refusals/name-is-reached-through-the-globals-of-a-function-by-a-string/). A name computed at run time is a [limitation](limitations.md#extract-method). |
| [H-7](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-7-order-and-count) Order and count | Preserved: the call is where the selection was, and its arguments are plain variables: [evaluation-order-is-unchanged](../tests/cases/extract-method/expression/evaluation-order-is-unchanged/). The `def` runs once, when the module is loaded, and only binds the name. Refused where a condition that Python tests by jumping, such as `a and b` in an `if` or `a < b < c` in a `while`, would be returned and tested again: [condition-of-an-if-tested-by-jumping](../tests/cases/extract-method/refusals/condition-of-an-if-tested-by-jumping/), [chained-comparison-in-a-while-condition](../tests/cases/extract-method/refusals/chained-comparison-in-a-while-condition/); as a value, it is tested as often as before: [condition-used-as-a-value](../tests/cases/extract-method/expression/condition-used-as-a-value/). |
| [H-8](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-8-arguments-that-are-not-always-evaluated) Arguments that are not always evaluated | Preserved: the selection is a whole operand, or whole statements, and the arguments are variables: [conditional-expression](../tests/cases/extract-method/expression/conditional-expression/). Refused where a variable might not be assigned: [variable-possibly-unbound](../tests/cases/extract-method/refusals/variable-possibly-unbound/). |
| [H-9](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-9-constants) Constants | Refused where a string has a role by its place: a docstring that would stop being one, and a string that would become the docstring of the new function: [docstring-in-selection](../tests/cases/extract-method/refusals/docstring-in-selection/), [string-statement-would-become-the-docstring](../tests/cases/extract-method/refusals/string-statement-would-become-the-docstring/). |
| [H-10](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-10-arithmetic-context) Arithmetic context | Cannot arise: Python has no arithmetic context that depends on where code is. A `from __future__` import holds for the whole file. |
| [H-11](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-11-copies-of-values) Copies of values | Preserved: arguments are the same objects, and only variables are copied: [only-reads-and-mutates](../tests/cases/extract-method/statements/only-reads-and-mutates/), [self-is-passed-like-any-variable](../tests/cases/extract-method/methods/self-is-passed-like-any-variable/). Refused where another function could see a stale copy: [closure-would-capture-a-copy](../tests/cases/extract-method/refusals/closure-would-capture-a-copy/), [enclosing-variable-changes-when-a-generator-resumes](../tests/cases/extract-method/refusals/enclosing-variable-changes-when-a-generator-resumes/). |
| [H-12](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-12-identity-of-objects-and-functions) Identity of objects and functions | Preserved: one function object is created, when the module is loaded, and the tool checks that nothing else can get it. Objects created in the selection are created once per call, as before: [decorated-function-in-selection](../tests/cases/extract-method/statements/decorated-function-in-selection/). Refused inside an expression that CPython computes once and shares, made of literals, operators, `__debug__`, tuples, slices, subscripts, and conditions, or compiled to one constant by the running Python: [part-of-a-tuple-of-literals](../tests/cases/extract-method/refusals/part-of-a-tuple-of-literals/), [operand-of-an-operation-of-literals](../tests/cases/extract-method/refusals/operand-of-an-operation-of-literals/), [item-of-a-tuple-of-literals-that-indexes](../tests/cases/extract-method/refusals/item-of-a-tuple-of-literals-that-indexes/), [debug-flag-in-a-tuple](../tests/cases/extract-method/refusals/debug-flag-in-a-tuple/). |
| [H-13](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-13-lifetime) Lifetime | As for Extract Non-capturing Lambda / IIFE: every variable the statements assign is returned, so its object lives as long as before: [with-statement-in-selection](../tests/cases/extract-method/statements/with-statement-in-selection/), [scratch-variable-stays-inside](../tests/cases/extract-method/statements/scratch-variable-stays-inside/). |
| [H-14](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-14-initialization-of-the-types-or-modules-involved) Initialization of the types or modules involved | Preserved: the function is defined before the statement that holds the selection, so code that runs while a class or a decorated function is being defined finds it: [decorator-calls-the-function-while-it-is-defined](../tests/cases/extract-method/placement/decorator-calls-the-function-while-it-is-defined/), [class-body-calls-the-method-while-the-class-is-defined](../tests/cases/extract-method/placement/class-body-calls-the-method-while-the-class-is-defined/), [function-defined-in-a-conditional-block](../tests/cases/extract-method/placement/function-defined-in-a-conditional-block/). No import is added. |
| [H-15](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-15-failure) Failure | Preserved: an exception leaves the function as it left the selection: [exception-propagates-unchanged](../tests/cases/extract-method/statements/exception-propagates-unchanged/). Refused where a write would be lost: [write-lost-when-an-exception-is-caught](../tests/cases/extract-method/refusals/write-lost-when-an-exception-is-caught/), including by a chained assignment that stores its first target before a later one fails to unpack: [chained-assignment-unpacks-after-storing-its-first-target](../tests/cases/extract-method/refusals/chained-assignment-unpacks-after-storing-its-first-target/). Refused where a function made before the selection reads a variable that the selection assigns, and the selection could raise after the assignment, so that the function would see the old value: [closure-sees-the-old-value-when-a-global-is-unbound](../tests/cases/extract-method/refusals/closure-sees-the-old-value-when-a-global-is-unbound/), [closure-sees-the-old-value-when-unpacking-fails](../tests/cases/extract-method/refusals/closure-sees-the-old-value-when-unpacking-fails/). The extra frame in a traceback is a [limitation](limitations.md#what-a-program-can-observe-about-itself). |
| [H-16](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-16-suspension-and-concurrency) Suspension and concurrency | Refused: the selection cannot suspend: [await-expression](../tests/cases/extract-method/refusals/await-expression/), [yield-expression](../tests/cases/extract-method/refusals/yield-expression/). Preserved in a coroutine or generator when the selection does not: [async-function-without-await-in-selection](../tests/cases/extract-method/expression/async-function-without-await-in-selection/), [generator-function-without-yield-in-selection](../tests/cases/extract-method/expression/generator-function-without-yield-in-selection/). |
| [H-17](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-17-access-linkage-and-scope-of-the-new-place) Access, linkage and scope of the new place | Refused where the selection needs its place: no enclosing function, a private name of a class, `super()`, or `locals()`: [module-level-expression](../tests/cases/extract-method/refusals/module-level-expression/), [class-body-expression](../tests/cases/extract-method/refusals/class-body-expression/), [comprehension-at-module-level](../tests/cases/extract-method/refusals/comprehension-at-module-level/), [default-value-of-a-module-level-function](../tests/cases/extract-method/refusals/default-value-of-a-module-level-function/), [private-attribute-in-a-method](../tests/cases/extract-method/refusals/private-attribute-in-a-method/), [private-new-name-called-in-a-method](../tests/cases/extract-method/refusals/private-new-name-called-in-a-method/), [zero-argument-super](../tests/cases/extract-method/refusals/zero-argument-super/), [locals-in-selection](../tests/cases/extract-method/refusals/locals-in-selection/). Preserved from a method of a nested class and from a local function: [method-of-a-nested-class](../tests/cases/extract-method/placement/method-of-a-nested-class/), [parameters-of-a-local-function](../tests/cases/extract-method/expression/parameters-of-a-local-function/). |
| [H-18](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-18-attributes-and-markers-tied-to-a-declaration) Attributes and markers tied to a declaration | Preserved: decorators stay on the enclosing function, and the new function has none: [static-method](../tests/cases/extract-method/methods/static-method/), [class-method](../tests/cases/extract-method/methods/class-method/). The comments above the enclosing function stay with it, and the first lines of the file stay first: [comments-above-the-enclosing-function-stay-with-it](../tests/cases/extract-method/placement/comments-above-the-enclosing-function-stay-with-it/), [first-line-and-encoding-declaration-stay-first](../tests/cases/extract-method/placement/first-line-and-encoding-declaration-stay-first/). |
| [H-19](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-19-code-the-tool-does-not-see-in-this-configuration) Code the tool does not see in this configuration | Refused when a file of the workspace does not parse, for a name in code that never runs, and where code that the tool does not analyze spells the name: [name-is-in-code-that-never-runs](../tests/cases/extract-method/refusals/name-is-in-code-that-never-runs/), [doctest-uses-the-name](../tests/cases/extract-method/refusals/doctest-uses-the-name/), [script-without-a-suffix-uses-the-name](../tests/cases/extract-method/refusals/script-without-a-suffix-uses-the-name/). Python has no conditional compilation. Code outside the workspace, another Python that the program starts, and files that are not Python source are a [limitation](limitations.md#extract-method): [limitation-another-python-lists-the-names-of-the-module](../tests/cases/extract-method/expression/limitation-another-python-lists-the-names-of-the-module/). |
| [H-20](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hazards.md#h-20-where-code-runs-seen-from-inside) Where code runs, seen from inside | Refused where the selection looks at its own function or caller: [zero-argument-super](../tests/cases/extract-method/refusals/zero-argument-super/), [locals-in-selection](../tests/cases/extract-method/refusals/locals-in-selection/), [helper-reads-the-locals-of-its-caller](../tests/cases/extract-method/refusals/helper-reads-the-locals-of-its-caller/). `__name__` and `__file__` are the module's, which is the same. The frame, and what `warnings` and `logging` take from it, is a [limitation](limitations.md#what-a-program-can-observe-about-itself), and so are a list of the names of the module, which shows the new function, and the code object of the enclosing function, which calls the new function and fails with other globals ([limitations](limitations.md#extract-method)): [limitation-code-of-the-function-runs-with-other-globals](../tests/cases/extract-method/expression/limitation-code-of-the-function-runs-with-other-globals/). |

## Refusals

The codes are in [refusal-codes.md](../refusal-codes.md).
Everything that [Extract Non-capturing Lambda / IIFE refuses](extract-iife.md#refusals) inside a function is refused, and also:

- the selection is not inside a function or a lambda: it is at module level, in a class body, or in a default value, decorator, or comprehension there, where its variables are attributes of the module or the class (`no-enclosing-function`);
- the name cannot be the name of a function (`invalid-function-name`), is used or could be read (`function-name-taken`), is looked up by a framework or by Python (`function-name-has-a-role`), could be bound by a star import (`star-import-may-bind-function-name`), or could be reached by its spelling (`dynamic-access-possible`);
- the selection is in a class and uses a private name such as `__total`, or the new name is one: a class body mangles such a name, and module level does not (`private-name-in-class`);
- the statements start with a string, which would become the docstring of the new function (`string-would-become-docstring`);
- the top-level statement that holds the selection, or the first selected statement, does not start its line, or continues the line before it after a backslash (`invalid-selection`).

## Command

```shell
riktig-py extract-method --experimental --workspace . --file src/order.py --range 12:5-14:20 --new-name compute_tax
```

In a batch:

```json
{"refactoring": "extract-method", "location": {"file": "src/order.py", "start": {"line": 12, "column": 5}, "end": {"line": 14, "column": 20}}, "options": {"newName": "compute_tax"}}
```

See [the command line](command-line.md) for the options every command accepts.
