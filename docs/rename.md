# Rename

Renames a local, parameter, function, class, module-level name, [method](#methods), or [instance attribute](#instance-attributes), with every reference across the workspace, following Python's scope rules.
The tool then compiles the result and re-binds every name, and refuses if any would refer to something else.

## What is renamed

- The cursor is on a declaration or any reference.
- `from m import x` is one name with `m.x`; with `as`, the two are separate.
- `m.x` for a workspace module `m`, also through packages.
  Where `m` may be something else and the attribute has the old or new name, it is refused.
- A keyword argument, when the callee is [provably the function](#parameters-and-keyword-arguments).
- `__all__` strings, when it is a literal list or tuple changed only by `=`, `+=`, `.append`, or `.extend`.
- Other strings and comments stay; a string equal to the old name gives the warning `string-matches-name`.

## Names that are also builtins

A global whose old or new name is, or may be added as, a builtin is renamed only when nothing can read it while it is unbound: a module-level statement binds it unconditionally before any read, without an import cycle, and nothing deletes it.

## Dynamic access options

Each option lets Rename proceed past code that may use a name by its spelling.
Each such use gets the warning `dynamic-access`, and the program can behave differently or fail.

| Option | Covers |
|---|---|
| `allowLocalsAccess` | `locals()`, and `vars()` and `dir()` without arguments |
| `allowGlobalsAccess` | `globals()`, `__globals__`, `f_globals` |
| `allowEvalAccess` | `eval`, `exec`, `compile` |
| `allowFramesAccess` | `f_locals`, `__closure__`, and other [frame readers](#frames) |
| `allowGetattrAccess` | `getattr`, `setattr`, `hasattr`, `delattr`, and their dunder forms |
| `allowNamespaceDictAccess` | `__dict__`, `vars(x)`, `__class__` |
| `allowStarImportAccess` | [star imports](#star-imports) that are not followed |
| `allowKwargsAccess` | a `**` call that may pass a renamed parameter |
| `allowMatchingStringsAccess` | [strings](#names-in-strings) that name the old or new name |
| `allowMainImportAccess` | `import __main__` |
| `allowSysModulesAccess` | `sys.modules` |
| `allowImportModuleAccess` | `importlib.import_module`, `__import__`, and a module used as a value |

`allowDynamicAccess` is all of them.
On the command line each is a flag, such as `--allow-eval-access`.

### Star imports

Rename follows a star import only when certain: it means one workspace module, the old and new names are equally public and no builtins, no file has the new name as a word, and no importer binds the old name, has such a submodule, or defines `__getattr__`.
The `__all__` of each module that a star import reads must be fully known too.
Otherwise it is refused; `allowStarImportAccess` lifts this, except for an `__all__` of the renamed module that is not made of literals.

### Frames

Renaming a variable is refused when the workspace uses something that reads variables by name, such as `f_locals`, `__closure__`, or `inspect.getargvalues` ([list](../src/riktigrefactor/frames_of_python.py)).
What only gives a frame, such as `sys._getframe`, does not count.
For a local variable or parameter, neither does code that only asks `f_locals` for other names that it spells, as in `frame.f_locals["self"]` or `"self" in frame.f_locals`.

## Names in strings

For the old and new name, these are refused unless `allowMatchingStringsAccess` is given:

- a path that a library resolves, such as `mock.patch("lib.describe")`, or a module and name in one call;
- a format field such as `"{0.VERSION}"`;
- code in strings or bytes (doctests, `exec`, `timeit`, `-c`), a script without a suffix, or a text doctest.

Also refused: a string that reaches a type position, such as an annotation or `cast("Order", x)`, and, where the workspace imports `pickle` or the like, a string that names an object, as in `namedtuple("Point", ...)`.
A function that a string names may be called with any keyword.

## Instance attributes

With the cursor on `self.name` in a method, the attribute is renamed when the workspace shows which objects can have it:

- every `.name` is `self.name` in an undecorated method of one class, or of an [unrelated class](#attributes-of-unrelated-classes), with `self` never rebound;
- the class assigns it, has no base but `object`, no keyword or decorator, neither name nor `__slots__` or attribute hooks in its body, and is used only by calling and importing it;
- nothing else has the new name, and no class pattern, protocol, abstract class, mapping pattern, Python itself, or [library that gets the object](move-static-member.md#objects-that-a-library-gets) looks for either name.

`--trust-type-hints` also accepts `.name` on [hinted objects](#type-hints) and `self` in decorated methods.
`--allow-open-class` renames although the class is used otherwise or a library gets it, with the warning `open-class`; the program can fail.
`allowDynamicAccess` does not include it.

### Attributes of unrelated classes

`self.name` in another class stays when the two are proven never to meet: unrelated plain top-level classes that nothing hands out, without reflection in the workspace.
Code that may use the attribute by spelling is refused unless an option allows it.

## Methods

With the cursor on a method's `def` or on `obj.name`, the method is renamed in the whole *family* of related workspace classes.
Each `.name` in the workspace must be proven to be on the family, or on something else.

Certainly the family: `self` in a plain method (or with [known decorators](#decorators) or pytest marks), `cls` in class methods and `__new__`, `super()`, the class itself, a new object, and a variable that only ever gets new objects.
Certainly something else: literals, `str(x)` and the like, standard modules, and other families that hold to these rules.
Anything else, such as a parameter or `self.order`, is refused unless [type hints are trusted](#type-hints).

Also refused:

- a family class that is in another class or conditional, has an unknown [base](#base-classes-from-the-standard-library), keyword, decorator, type parameter, `__slots__`, or `__getattr__`, or may be rebound;
- the name defined twice (except a property), used in the class body, or set on an object;
- a family class that has the new name;
- a name that Python, unittest, a protocol, or a build file looks for, a private name, a name in a stub, or a class pattern with it;
- a method used as a value while the workspace imports `pickle` or the like;
- a string type with the name, or any way to reach the method without `.name`.

### Decorators

`property`, `staticmethod`, `classmethod`, `cached_property`, `cache`, `lru_cache`, `abstractmethod`, `contextmanager`, `asynccontextmanager`, `final`, and `override` are accepted, when certainly the standard ones.
A property is renamed with its setter and deleter and its assignments.
Refused: a family class that redefines or extends the property otherwise, and `Order.total` on the class.
`cached_property` changes the name in the object's `__dict__`, so in saved data.

### Reflection

A method is renamed only when the workspace uses nothing that could get its class or function, other than what is [known to be harmless](../src/riktigrefactor/reflection.py).
So dunder attributes such as `__class__`, modules such as `ctypes` and parts of `inspect` and `gc`, patched builtins, computed format strings, and `unittest.TestCase` made with computed names can refuse.
The [options](#dynamic-access-options) lift some of these.

### Classes that other code may get

`C.show(other)` gives a method an unrelated `self`, so a family class may only be called, subclassed, type-tested, or used through `super()` and names that it binds.
Any other use, such as as a value or annotation, or a [library that gets it](move-static-member.md#objects-that-a-library-gets), is refused unless `--allow-open-class` is given.

pytest finds methods of `Test*` classes, so these give the warning `framework-may-use`; unittest test methods are refused.

### Base classes from the standard library

Bases may be workspace classes, or builtins and standard classes that are in [a table](../src/riktigrefactor/names_of_standard_bases.py) of the names that each has or looks up, derived by a test.
The old and new names must not be in it.
A base from another package is refused.

## Type hints

Python does not check hints, so they prove nothing by default.
`--trust-type-hints` believes them for methods and instance attributes ([specification](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/correctness-and-refusal-principles.md#trusted-type-hints)).
Run a type checker first; `# type: ignore` and unannotated functions are not checked.
Each hint that the result rests on gets the warning `type-hint-trusted`; a wrong hint can change behavior.

### What is believed

- Annotations with workspace or standard classes, unions, `Self`, `type[...]`, `Final`, `ClassVar`, aliases, and collections of these.
- `cast` and `isinstance`.
- `self` and `cls`.
- What follows from these by assignment, calls, properties, `await`, `with`, items, loops, and attributes with only known assignments.

### What is not believed

A missing hint, `Any`, `object`, a protocol, abstract class, type variable, callable, or another package's class; a possibly result-changing decorator or replacement; and contradicting hints.
Code that gets classes from hints, such as `singledispatch`, is refused.
The option lifts nothing else; a class also used as a value needs `--allow-open-class` too.

## Parameters and keyword arguments

Positional-only parameters, `*args`, and `**kwargs` are always safe.
For others:

- When every call is known (an undecorated function, bound once, only called), keyword arguments are renamed, and a `**` call refuses (`allowKwargsAccess` lifts this).
- Otherwise the rename needs that no unknown callee gets a keyword with either name, and that no call unpacks `**`.
- A dict key with the name, in a call that gets the function or `kwargs=`, refuses.
- A parameter is refused when code outside the workspace may call the function: a method that an outside base also has, or a function or class that the program gives to such code.

## Why behavior is preserved

This is the specification's [safety argument](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/rename.md#safety-argument).
Only spelling changes, so behavior can change only through what depends on spelling: names in the source (an [allow-list](../src/riktigrefactor/rename_allow_list.py) of syntax, then re-binding), names that Python or libraries look up, attributes, keyword arguments, and strings.

*Assumptions:* the workspace is the whole program; nothing depends on [what a program can observe about itself](limitations.md#what-a-program-can-observe-about-itself); libraries pass only their own keywords; no computed string names the symbol; and trusted hints are right.
[hazards.md](hazards.md) answers each hazard, with test cases.

## Names that pytest looks up

Renaming a name that pytest finds (tests, `Test*` classes, hooks, fixtures) is accepted, with the warning `framework-may-use`.
Parameters that name fixtures, and strings such as `usefixtures("db")`, are not renamed ([limitations](limitations.md#rename)).

## What is refused

- Other attributes and class-body names, builtins, outside names, modules (write `import m as k` first), and undefined names.
- A new name that is not an NFKC identifier.
- Dunder, private, and unittest names, and names that an entry point or logging configuration mentions.
- A collision or capture, also in a class body whose metaclass may have `__prepare__`.
- A replaced module, or code that may use the name by spelling.
- Visible source text: template strings, some f-string `=` fields (others are rewritten), and string annotations.
- A module that may have another name: a pytest import root, a changed import path, or a built-in module's name.
- A name imported from two modules, or one that collides with a submodule.
- Keywords that cannot be traced, also those that Python passes to `__init_subclass__`, `__new__`, or `__replace__`.
- An `__all__` that cannot be analyzed.
