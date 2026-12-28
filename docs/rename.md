# Rename

Rename renames a local, parameter, function, class, or module-level name, a [method](#methods), or an [instance attribute](#instance-attributes), and every reference to it across the workspace, including through imports: `from m import x`, `import m; m.x`, and `import m as k; k.x`.
It uses the tool's scope analysis (see [the semantic model](semantic-model.md)), and so follows Python's own rules: function, class, comprehension, lambda, and type-parameter scopes, `global` and `nonlocal`, class bodies whose names are not visible in methods, walrus targets in comprehensions, `except ... as`, and `match` captures.

After renaming, the tool re-parses the result, compiles it, and re-binds every name in the workspace; it refuses if any name would refer to something else (a capture, an un-shadowing, or a merge of two variables).

## What is renamed

- The cursor can be on a declaration or on any reference.
- `from m import x` without `as` binds the name `x` in the importing module to `m.x`; they are one name, so renaming either renames both, in every importer (and through re-exports).
  With `as`, the two are separate: the cursor on `x` in `from m import x as y` renames `m.x` and keeps `y`; the cursor on `y` renames only `y`.
- `m.x` where `m` is a workspace module is a reference to the module-level name `x` of `m`.
  So is `package.m.x`, however the package got its attribute `m`: from `from . import m` in its `__init__`, or because some file imports the submodule.
  A name counts as the module only when [everything that can bind it](semantic-model.md#what-a-name-can-mean) is an import of that module.
  Where it may be the module or something else, and its attribute is spelled like the old or the new name, the rename is refused (`dynamic-access-possible`).
- A keyword argument `f(x=1)` is renamed with the parameter when the callee is provably the function (see below).
- The strings of `__all__` that name a renamed module-level name are updated, when `__all__` is a list or tuple of string literals that is changed only with `=`, `+=`, `.append`, or `.extend`; otherwise the rename is refused.
- The [dynamic access options](#dynamic-access-options) rename even when code may use the name by its spelling.
- Other strings, comments, and docstrings are not changed; a string equal to the old name gives the warning `string-matches-name`.

## Names that are also builtins

Python looks a name up in `builtins` when the module has no global of that name at that moment.
So a rename from or to the name of a builtin changes what a read finds while the global is unbound.
Where the old or the new name may be a builtin, a global is renamed only when, in each file that binds it, all of this holds, and otherwise refused with `binding-would-change`:

- a statement directly in the module binds it unconditionally, and nothing before that statement, or in its own right side, may run a read of it;
- no import before that statement is part of an import cycle with the file;
- nothing deletes it, also not the end of an `except ... as` clause or code in another module.

A name may be a builtin when Python defines it, or when the workspace may add it: `builtins.name = ...`, `setattr` on `builtins`, `builtins.__dict__`, `mock.patch("builtins.name")`, or `gettext.install`.

## Dynamic access options

Each option is off by default, and lets Rename proceed past one kind of code that may use a name by its spelling.
An option is named for the construct written in the code, not for what it can reach: `locals()` at module level needs `allowLocalsAccess`, although it reads the globals.
Each use that is let through gets the warning `dynamic-access`, and the program can behave differently or fail.
A refusal that an option would lift names it in its suggestion.

| Option | Covers |
|---|---|
| `allowLocalsAccess` | `locals()`, and `vars()` and `dir()` without arguments |
| `allowGlobalsAccess` | `globals()`, `__globals__`, `f_globals` |
| `allowEvalAccess` | `eval`, `exec`, `compile` |
| `allowFramesAccess` | `f_locals`, `__closure__`, and [what else reads the variables](#frames) of a frame or a closure |
| `allowGetattrAccess` | `getattr`, `setattr`, `hasattr`, `delattr`, and for instance attributes `__getattribute__`, `__setattr__`, `__delattr__` |
| `allowNamespaceDictAccess` | `__dict__`, `vars(x)`, and for instance attributes `__class__` |
| `allowStarImportAccess` | `from m import *`, where it is not [followed](#star-imports) |
| `allowKwargsAccess` | a `**` call that may pass a renamed parameter |
| `allowMatchingStringsAccess` | a [path or code in a string](#names-in-strings) that names the old or new name; for instance attributes, any string or format field that does |
| `allowMainImportAccess` | `import __main__` reaching the script that runs |
| `allowSysModulesAccess` | `sys.modules`, when renaming a module-level name |
| `allowImportModuleAccess` | `importlib.import_module`, `__import__`, and other functions that return a module, a module used as a value, and an attribute of a name that may or may not be the module, when renaming a module-level name; reading an attribute of a module that it does not bind, other than one that every module has and that hands out nothing such as `__name__`, counts as using it as a value, so `lib.__getattribute__("f")` does (the attributes that reach the namespace, such as `__dict__`, `__setattr__` and `__getstate__`, are [derived](../src/riktigrefactor/module_attributes.py) from the running Python) |

`allowDynamicAccess` (`--allow-dynamic-access`) is all of them.
On the command line each option has its own flag, such as `--allow-eval-access`.

### Star imports

A star import gives the importing module the name too, also through other star imports, and Rename changes the uses there and the names in each `__all__`.
It does so only where that is certain; otherwise it refuses, unless `allowStarImportAccess` is given:

- each star import of the modules involved means one module of the workspace;
- the old and new names are both public or both start with an underscore, and neither is a builtin;
- no file of the workspace has the new name as a word, so it cannot hide anything where it arrives;
- no importing module binds the old name itself, has a submodule of that name, or defines `__getattr__`.

Every string of the `__all__` of each module that a star import reads must be known too, or the rename is refused (`dunder-all-not-analyzable`).
It is not known when anything but the statements of the module itself may set or change the list: `lib.__all__ = [...]` or `from lib import __all__` in any file, a use of `lib.__all__` that may keep the list, `globals()["__all__"]`, the word `__all__` in another string or a script, such as code for `exec`, or code that copies names that it computes into the module, as `vars(lib).update(vars(other))` does.
Going through the list, comparing it, and copying it with a builtin such as `sorted` is accepted.
[dunder_all.py](../src/riktigrefactor/dunder_all.py) decides this for every refactoring that follows star imports; those that keep the name find its uses whatever the list holds.

### Frames

A frame gives the variables of its function by name (`f_locals`, `inspect.getargvalues`), a traceback gives frames, and `inspect.getclosurevars` gives the variables of a closure by name.
So a rename of a variable or parameter, local or global, is refused (`dynamic-access-possible`) when the workspace uses anything that reads variables by name: the attributes `f_locals` and `__closure__`, `inspect.getargvalues`, `inspect.getclosurevars`, `inspect.getgeneratorlocals` and its relatives, and `capture_locals` of `traceback`.
What only gives a frame or a traceback, such as `sys._getframe`, `f_back`, `__traceback__`, or `sys.settrace`, does not count: code of the workspace needs one of those to get a variable from it.
The [list](../src/riktigrefactor/frames_of_python.py) holds all that a test finds in the running Python, by calling the functions of `gc`, `inspect`, `sys`, `threading`, `traceback`, `types`, and `warnings` with what ordinary code has, and by reading the attributes of exceptions, functions, generators, coroutines, frames, and tracebacks.
A frame or traceback that reaches a library outside the standard library is not followed.

## Names in strings

A string that a library resolves to a module-level name is refused with `dynamic-access-possible`, for the old and the new name:

- a path, as in `mock.patch("lib.describe")`, `pkgutil.resolve_name("lib:describe")`, and the `"()"` of a logging configuration, starting with any name the module can be imported by, with anything before or after it (`"ext://lib.stream"`), and going through modules that import it;
- a path after a computed module, as in `f"{module}.describe"` and `"%s.describe" % module`;
- the module and the name in one call, as in `mock.patch.multiple("lib", describe=...)`, also with the module itself as the argument;
- a format field, as in `"{0.VERSION}".format(lib)`;
- code: doctests where the workspace imports `doctest`, the arguments of `timeit`, `cProfile.run`, `exec`, `eval`, and similar functions, also through a variable, the string after `"-c"`, and the `input` of a process; each may be a string or bytes;
- a [script without a suffix](limitations.md#files-that-are-not-read), or a doctest of a text file, that mentions the name.

`allowMatchingStringsAccess` lifts these.
A function that such a string names can be called with any keyword, so its parameters are treated like those of a [function used as a value](#parameters-and-keyword-arguments).
The words of the code, and the keys of a dict next to the function, as in `{"()": "lib.make_handler", "stream": out}`, then count as keyword arguments.
A string that `typing` takes for a type, such as `Optional["Order"]` or `cast("Order", x)`, is refused like a [string annotation](#what-is-refused).
Any other string that reads as an expression naming the old or the new name of a global is refused (`string-names-symbol`) where it reaches a type position in the workspace: an annotation, a type alias, a bound of a type parameter, the slice of a subscript that is read, an argument of something from `typing`, `types`, `annotationlib`, or `dataclasses`, or a write to `__annotations__`.
It is followed through `+`, `%`, f-strings, conditional expressions and displays, through the names that it is assigned to, and through the parameters of a function of the workspace that is called by its name, so `Box["Order"]` of a generic of the workspace and `Alias = "Order"` with `Alias` used in an annotation are refused.
A string that gives an object its name, as in `Point = namedtuple("Point", "x y")`, `Color = Enum("Color", ...)`, `type("Order", ...)`, an assignment to `__name__` or `__qualname__`, or a `__reduce__` that returns `"MISSING"`, is refused (`string-names-symbol`) where it equals the old or the new name of a global and the workspace imports a module that pickles, such as `pickle`, `shelve`, `multiprocessing`, or `concurrent.futures`: pickle looks the global up by that string.
Any other string that equals the old name gives the warning `string-matches-name`.

## Instance attributes

With the cursor on `self.name` in a method, the attribute is renamed when the workspace shows which objects can have it:

- every `.name` in the workspace is `self.name` in a method of one class, or of [an unrelated class](#attributes-of-unrelated-classes) that keeps its own, where `self` is the method's first positional parameter, never rebound, and the method is not decorated;
- the class assigns `self.name`;
- the class has no base other than `object`, no class keyword or decorator, defines neither the old nor the new name nor `__slots__` or an attribute hook in its body, and is used only by calling it (and importing it), so it has no subclasses;
- no attribute has the new name, except `self.name` in [an unrelated class](#attributes-of-unrelated-classes); and no class pattern matches either name;
- where the workspace uses `runtime_checkable`, no class with a base declares either name, since `isinstance` with a protocol looks for the attribute by name;
- the workspace does not mention an abstract class or protocol of the standard library that looks for either name, such as `Traversable` for `name` ([a table](../src/riktigrefactor/names_looked_up.py) lists them), and has no mapping pattern, which calls `get`, where it may register a class as a mapping;
- [no library visibly gets the class or an object of it](move-static-member.md#objects-that-a-library-gets), as in `logger.addHandler(self)`, since it can look for any attribute by name;
- neither name is one that Python itself looks up on any object, such as `keys` for `**x`.

With [`trustTypeHints`](#type-hints), `.name` on another object is accepted where a hint says what the object is, and so is `self` in a method with a decorator, such as a property.

A class that is used other than by calling it (a value in a list, a base class) is refused, because the tool cannot follow it.
With `allowOpenClass` (`--allow-open-class`), the attribute is renamed in spite of that and of a library that gets an object, and each such use gets the warning `open-class`; the program can behave differently or fail.
The option also leaves alone `self.name` in the methods of other classes that have no base other than `object` and no class keyword.
Where another class uses the new name, the option also accepts code that may hand out either class, with the warning `open-class` at each such place.
The other conditions above still apply, so without `trustTypeHints`, `.name` on anything but `self`, and `self.name` in a class with a base, are still refused.
`allowDynamicAccess` does not include this option.

### Attributes of unrelated classes

`self.name` in another class keeps its name, whether it is the old or the new one, when the two classes are proven never to meet, with the same checks as for a [method](#methods):

- neither class is related to the other through base classes, and both are plain classes at the top level of a module, without decorators, class keywords, attribute hooks, or a `global` statement in the body;
- nothing hands out either class or one of its functions, as `Match.total(game)`, `globals()["Match"]`, a list of classes, or `describers.append(describe)` in the class body do: the function could then run on an object of the other class;
- no code of the workspace uses reflection that could find them, such as `gc.get_objects()`.

Code that may use the attribute by its spelling is refused with `dynamic-access-possible`, unless the matching [option](#dynamic-access-options) is given: a string equal to the old or new name (or a format field that reads it), `__dict__`, `__getstate__`, `__reduce__`, `__reduce_ex__`, and `__dir__`, also in a string, `__class__`, `eval`, `exec`, `compile`, `vars`, and `getattr` and its relatives with a name that is not a literal.

## Methods

With the cursor on the name in the `def` of a method, or on `obj.name` where `obj` is certainly of a class that has the method, the method is renamed with every method that it overrides or that overrides it.
The *family* of a class is the class with all classes of the workspace that are related to it through base classes; every method of the family with the name is renamed.
Python looks a method up by its spelling on whatever object is there, so each `.name` in the workspace must be proven to be on the family, and is renamed, or on something else, and stays.

These are certainly of the family of `C`:

- `self` in a method without a decorator, with [decorators that are known](#decorators), or with only decorators such as `pytest.fixture` and `pytest.mark.slow`, and `cls` in a class method and in `__new__`, where the parameter is never assigned again and the class body does not use the method;
- `super()` and `super(C, self)`;
- `C` itself, also through an import;
- a new object, `C(...)`, unless the family defines `__new__`;
- a variable of a function or a module, where every statement that binds it assigns a new object to it, as `order = C()` does, and nothing else can set it.

The name may be used as a value, as in `action = order.total`.

These are certainly something else, so their `.name` stays: a literal, `str(x)` and the like, a variable that only holds those, a module of the standard library such as `os.path`, and the same expressions for another family that holds to the rules below.
Everything else, such as a parameter, an item of a list, or `self.order`, may be any object, and the rename is refused (`attribute-not-supported`), also where an annotation says what it is, unless [`trustTypeHints`](#type-hints) is given.

The rename is also refused when:

- a class of the family is in another class, or under an `if` or the like at module level, has a base class that is not [known](#base-classes-from-the-standard-library), a class keyword, decorator, or type parameter, or defines `__slots__`, `__getattr__` or a similar hook, or its name may be bound to something else (`attribute-not-supported`);
- the name is defined twice, except as the parts of a property, under an `if`, by something other than a `def`, or with a decorator that is not [known](#decorators); the class body uses it, as in `cost = property(total)`; or an object gets an attribute with the name, unless it is a property (`attribute-not-supported`);
- a class of the family has the new name, or it is used on what may be an object of the family (`binding-would-change`);
- Python looks for the old or the new name: a dunder name, a name such as `write` or `keys`, one that a runtime-checkable protocol declares, or one that a build file names (`runtime-protocol-name`); a private name (`private-name`); a name in a [stub](#what-is-refused) (`name-in-a-stub`); a class pattern with the name (`attribute-not-supported`);
- the method is used as a value, and the workspace imports `pickle` or another module that saves a method by its name (`attribute-not-supported`);
- a string annotation, or another [string that is a type](#names-in-strings), has the old or the new name as a word (`string-names-symbol`);
- code may reach the method without `.name` (`dynamic-access-possible`), as for [instance attributes](#instance-attributes), or uses [reflection](#reflection).

### Decorators

A method can have the decorators `property`, `staticmethod`, `classmethod`, `functools.cached_property`, `functools.cache`, `functools.lru_cache`, `abc.abstractmethod`, `contextlib.contextmanager`, `contextlib.asynccontextmanager`, `typing.final` and `typing.override`, also combined in an order that Python accepts.
None of them uses the name for anything but a text.
The name of the decorator must certainly mean that one, so a `property` that the workspace defines is refused, and so is any other decorator (`attribute-not-supported`).

A property is renamed as one: its getter, `@total.getter`, `@total.setter` and `@total.deleter`, in every class of the family that defines it.
`order.total = 1`, `order.total += 1` and `del order.total` are renamed too, where `order` is certainly an object of the family, and every class that defines the name defines a property.
These are refused (`attribute-not-supported`):

- a class of the family that gives the name to something else, such as `total = 0`, or that adds to an inherited property with `@Order.total.setter`;
- `Order.total` on the class, whose functions could run on any object (`allowOpenClass` lifts this), and `Order.total = value`.

`functools.cached_property` keeps its value in the `__dict__` of the object under the name, so the name in saved data changes, as with an instance attribute, and code that reads the `__dict__` is refused (`dynamic-access-possible`).
The name also changes in the message of an error, such as that of a property without a setter.

### Reflection

Code that gets the class of an object, or the function of a method, can call the method with any object or make a subclass that the tool does not see.
So a method is renamed only where the workspace uses nothing but what is [known to be harmless](../src/riktigrefactor/reflection.py), and anything else is refused (`dynamic-access-possible`):

- names with two underscores on both sides: those that describe (`__name__`, `__doc__`), and the methods that Python calls with objects (`__init__`, `__eq__`, `__enter__`); not `__class__` (except as in `x.__class__.__name__`), `__code__`, `__get__`, `__set_name__`, `__subclasshook__`, or a name that a later Python adds; also in a string;
- modules of the standard library that hand out no class or function that they did not get, such as `json`, `os`, `asyncio`, `pty`, `tkinter`, and `typing` without `get_type_hints`; not `ctypes`, `runpy`, `pdb`, or `__main__`; of `sys`, `types`, `inspect`, `gc`, `pickle`, `importlib`, and `builtins` only [some names](../src/riktigrefactor/modules_without_reflection.py), such as `inspect.isclass`, `inspect.signature`, `pickle.dumps`, and `importlib.metadata.version`; and each only where its members are read, not as a value, as in `m = os`, and not where the workspace has a file or directory below the root with the module's name, such as `lib/json.py`, which the import may find first;
- a class of the standard library that the workspace does not replace, because an object of it could then be of any class: not `datetime.date = fake`, `mock.patch("builtins.str")`, `mock.patch.multiple("datetime", date=fake)`, or a patch whose target is computed; nor a function of `builtins`, `typing`, `functools`, and a few more, whose result is known; replacing `time.sleep`, `sys.stdout`, or `builtins.open` is harmless;
- `type(x)` that is printed, put in an f-string, or compared with `is` or with another `type(y)`, called as in `type(x)()`, or whose name is read;
- `classmethod` as a decorator in a class body.

An attribute of an object that the tool does not know is refused by its name: a private one that no code of the workspace defines, such as `_func_ref` of a `WeakMethod`; `sys` and `inspect`; `evaluate(owner=...)`, as `ForwardRef` has; and, where the workspace uses pytest, `cls`, `instance`, `function`, `module`, `obj` and others by which `request` or an item gives a test class.
The attributes of frames, code objects, generators, and tracebacks, such as `f_code`, `dir`, `locals`, and `attrgetter` or `methodcaller` with a computed name are refused too.
So is a format string that is not a literal or a variable that only ever gets literals, since `("{0.order." + name + "}").format(invoice)` looks up any name, also on an object that `invoice` holds: in `.format`, `.format_map`, `str.format`, and a `logging.Formatter` or `logging.basicConfig` with the style `{`; not where all that it formats are literals, or results of `str`, `len` and the like.
A `unittest.TestCase` looks up the method whose name it gets, so its methods are refused (`attribute-not-supported`) where the program makes one with a name that is not a literal, as in `OrderTest(name)`, or gives such a name to `unittest.main`.
The [options](#dynamic-access-options) lift these: `allowGetattrAccess` for names, `type`, and `classmethod`, `allowImportModuleAccess` for modules, and `allowMatchingStringsAccess` for strings.

### Classes that other code may get

A method can also be called with an object of another type, as `C.show(other)` does, and then its `self` is not of the family.
So every mention of a class of the family, of `cls`, and of `super()` must be one of these, and any other refuses the rename (`attribute-not-supported`):

- calling the class, or using it as a base class;
- `isinstance(x, C)`, `kind is C`, and `super(C, self)`;
- `super().__new__(cls)`, `object.__new__(C)`, and `C.__new__(C)`;
- `C.name` where the family binds the name in a class body: a static or class method, a variable, or a method that is called with an object of the family first; and `C.__name__` and the like;
- `C.name = value`.

So a class that is a value, an annotation, or named by a string annotation refuses, and so does `cls` that is passed on, `C.mro()`, `C.missing`, whose error holds the class, and `super(C, C)`.
An attribute with the name of the class on anything but a module that the tool knows, such as `x.C`, may be the class, and refuses too.
Where the workspace imports another package than pytest, a decorator, or a value that the class body binds to a name in any way, that may come from it refuses too, since a descriptor gets the class that holds it.
It is refused too when [a library visibly gets the class or an object of it](move-static-member.md#objects-that-a-library-gets), and may look for the name.
`allowOpenClass` lifts these, with the warning `open-class` at each; the program can behave differently or fail.

pytest finds methods by their names in a class whose name starts with `Test`: such a rename has the warning `framework-may-use`, as for a [function](#names-that-pytest-looks-up).
A test method of a `unittest.TestCase` is refused, since unittest finds it by its name and runs the tests in the order of their names.

[class_families.py](../src/riktigrefactor/class_families.py) proves what an object is, and [method_names.py](../src/riktigrefactor/method_names.py) checks the uses.

### Base classes from the standard library

A class can have any number of base classes, when each is a class of the workspace or one of these: `object`, the builtin exceptions, `dict`, `list`, `set`, `frozenset`, `tuple`, `str`, `bytes`, `int`, and `float`, the abstract classes of `collections.abc`, `UserDict`, `Counter`, `deque` and others of `collections`, `ABC`, `Enum` and its relatives, `Generic`, `Protocol`, `NamedTuple`, `Thread`, and `TestCase`, also as `Generic[T]` or `Dict[str, int]`.

[A table](../src/riktigrefactor/names_of_standard_bases.py) has every name that they have or look up on `self`, in any supported version of Python, since the program may run with another one than the tool.
A test derives it from the running Python.
The rename is refused (`attribute-not-supported`) when the old or the new name is in the table, as `add_note` for an exception is, which Python 3.11 added.
A class that is not in the table is refused, since it may look for a name that it makes up, as `ast.NodeVisitor` and `cmd.Cmd` do.
So is every class of another package: its source, where there is any, does not tell which names it makes up.

What such a base adds is part of the proof:

- `except OrderError`, also in a tuple, and `raise OrderError` do not count as code that gets the class.
  `sys.exc_info()` and `__exit__` give the class of an exception, so a class statement with a base that is not known refuses, where the class has one of the names.
- `Color(1)` gives an object, but `Color("Shade", "RED")` may make a class, so `.name` on its result is not known.
- `str(x)` and the like may give an object of a subclass of `str`, so for a class with such a base only a literal is certainly something else.
  With `trustTypeHints`, `x: dict` says nothing about a class that is based on `dict`, `x: float` nothing about one based on `int`, which type checkers accept for `float` (and `float` and `int` for `complex`, and `bytearray` for `bytes`), nor does `x: Saver` where `Saver` is a protocol.

A class in a function is a new class at each call, and all of them have the same methods, so it is renamed like one at the top level.

## Type hints

Python does not check type hints when the program runs, so they prove nothing, and most uses of a method in real code are on a parameter or an attribute.
With `trustTypeHints` (`--trust-type-hints`), Rename of a [method](#methods) or an [instance attribute](#instance-attributes) believes them:

- `order: Order` means that `order` is an `Order` or an object of a subclass, so `order.total` is renamed with `Order.total`, and stays when another class is renamed;
- an annotation that names a class, also in a string, does not count as code that gets the class.

This assumes that your project passes a type checker, such as mypy or pyright, so run it before you use the option.
Errors that you suppress with `# type: ignore` count as errors, and mypy skips functions without annotations unless you use `--check-untyped-defs` or `--strict`.
Riktig does not run the type checker for you.
See [Trusted type hints](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/correctness-and-refusal-principles.md#trusted-type-hints).

Each hint that the result rests on gets one warning, `type-hint-trusted`, at the hint; one more names the first annotation of the classes.
A hint that only confirms what is proven gives none.
If a hint is wrong, or code evaluates annotations to get a class, the program can behave differently or fail.
A refusal that this option would lift suggests it.

### What is believed

- An annotation of a parameter, a variable, an attribute, or a returned value: a class of the workspace or of the standard library, `Optional`, `Union` and `|`, `Self`, `type[Order]`, `Annotated`, `Final[...]`, `ClassVar[...]`, an alias of one of these, and collections such as `list[Order]` and `dict[str, Order]`.
- `cast(Order, x)`, and `isinstance(x, Order)` in the condition around the use, in an `assert`, or in an `if not isinstance(x, Order): return` before it, where nothing assigns `x` in between.
  In the other branch, `x` is one of the other classes of its union.
- `self` and `cls`, which type checkers know without a hint, also in a method with a decorator, and in a class that is not at the top level or has a base class from outside.
- What follows by one of these steps: an assignment, a new object, a call of an annotated function or method, a property, `await`, `with`, an item, a part, or a loop over a collection (also `.values()`, `.items()`, `.get()`, and `enumerate`), and an attribute without a hint, when every assignment to it in the workspace has a known type and the class has no base class from outside.

`None` in a union does not matter, since it has none of the names.
A union with another class is accepted where that class certainly does not have the name.

### What is not believed

The use is refused (`attribute-not-supported`), with what is missing and where, when the hint is missing or is `Any`, `object`, a protocol, an abstract class of the standard library, which any class can satisfy, a type variable, a callable, or a class of another package;
when the function has a decorator that may change its result; when the object may also be of another class that may have the name; when other code may replace the function, method or property that has the hint, as `Shop.make = ...`, `shop.make = ...`, or `mock.patch.object(Shop, "make")` does; when `with ... as order` assigns a hinted variable something that is not known; and when the hint contradicts another hint, a type test, or a value whose class is known, as `order: Order = Invoice()` does.
Not every contradiction is looked for: run a type checker to find them.
The items of a list that the code makes, as in `orders = [Order()]`, are not known without a hint, since other code can add to it.

Code that visibly gets a class from a hint is refused (`dynamic-access-possible`): `.registry` and `.dispatch` where the workspace uses `functools.singledispatch`, and `.type` where it uses `dataclasses.fields`.

The option lifts nothing else: [reflection](#reflection), [access by spelling](#dynamic-access-options), a base class that is not [known](#base-classes-from-the-standard-library), and strings with the name refuse as before.
`allowOpenClass` is independent of it: a class that is also used as a value, as in `kinds = [Order]`, needs both options, and the result has both warnings.

[type_hints.py](../src/riktigrefactor/type_hints.py) infers the types itself.
A type checker such as mypy or pyright would know more, but would be the only run-time dependency, needs the packages that the project imports, reports `Any` where this refuses with a reason, and takes a wrong step (such as an attribute that other code sets) without saying so.

## Parameters and keyword arguments

A parameter's name can be observed by callers that pass it by keyword.
Positional-only parameters (before `/`), `*args`, and `**kwargs` cannot be named by a caller, so they are always safe.
For other parameters:

- if the function is an undecorated `def` that is bound once and used only as the callee of calls (including through imports), every call is known: keyword arguments are renamed, and a call that uses `**` unpacking refuses the rename;
- a function whose module-level name may be rebound from elsewhere (`lib.f = ...`, `setattr(lib, ...)`, `globals()[...] = ...`) counts as an untraced callee;
- otherwise (methods, lambdas, decorated functions, functions used as values) the calls cannot be traced, and the rename is allowed only when no call anywhere in the workspace passes a keyword with the old or the new name to an unknown callee and no call uses `**` unpacking; a `**` call whose callee is an unshadowed builtin does not count.

Passing the new name raises `TypeError` now and would not after the rename.
That is ignored for a call by another name when the workspace uses the function only by calling it by its own name.
A parameter that is passed by keyword is also refused when a string such as `mock.patch("lib.function")` may replace the function for that call.

The refusal says which use made the calls untraceable.
With `allowKwargsAccess`, a `**` call does not refuse the rename: each one gets the warning `dynamic-access`, and the program can fail if it does pass the old name.

A library can also get the arguments from a dict, as `threading.Thread(target=work, kwargs={"size": 3})` does.
So when a call gets the function as an argument, or has an argument such as `kwargs=`, a dict key with the parameter's name refuses the rename too.

Code outside the workspace calls with the keywords of its own signature, as `argparse` calls `formatter_class(prog=...)`, and makes an action with `dest=...`.
So a parameter is refused, whatever the calls of the workspace pass, when code outside the workspace may call the function:

- a method of a class with a base class from outside the workspace, when that base, or a class in its order of base classes up to `object` and `type`, has an attribute of the method's name; that covers `__init__`, `__new__` and the special methods;
- a function or class that the program gives to code outside the workspace: as an argument of a call that may not be of the workspace, as a decorator, or by assigning it to an attribute of a library; it is followed through variables and parameters of the workspace, and a method is followed by its name.

A base class that cannot be looked into, such as one of another package or one that a call makes, counts as having the attribute.
A callee that star imports of the workspace give is code of the workspace when they can be followed: a module with an `__all__` of literals, or one that binds only its own names.
It counts as code outside the workspace when they cannot, as when the module's names may be set by computed names, such as with `globals()[name] = ...` or by giving `vars(module)` to a function.
A base class `object` counts as no base, since every class has it.
A builtin does not count as such code, since it calls what it gets without keywords, and neither does the `setter`, `getter`, or `deleter` of a property.
Neither do decorators of the standard library that give back the function, or call it with the arguments of the program's own calls, such as `functools.cache` and `contextlib.contextmanager`.

## Why behavior is preserved

This is the specification's [safety argument](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/rename.md#safety-argument) for Python.
Only spelling changes, so behavior can change only through something that depends on spelling:

1. *Names in the source.*
   Python resolves a name by its scope when it compiles the file, and looks globals, builtins, and attributes up by spelling at run time.
   The tool accepts the names, uses, and syntax on an [allow-list](../src/riktigrefactor/rename_allow_list.py); a file with syntax that is not on it, such as syntax of a later Python, refuses every rename.
   The re-binding check then compares every name in the workspace before and after.
1. *Names that Python or a library looks up.*
   Dunder names, private names, the methods of files and generators, and the names that unittest looks up are refused.
1. *Attributes.*
   A global is also an attribute of its module, and an instance attribute or a method can be read on any object.
   Where the workspace uses the name on an object that the tool does not know, the rename is refused if the module or the object can get there.
   For a method, every such use must be proven to be on its [family of classes](#methods) or on something else.
   Every base class is in the family too, or certainly has neither name, and all methods of the family with the name are renamed together, so each lookup finds the same function as before, in any order of base classes.
1. *Keyword arguments.*
   See [above](#parameters-and-keyword-arguments).
1. *Strings.*
   See [above](#names-in-strings).

With `trustTypeHints`, what the warnings name is assumed too.

*Assumptions:* the workspace is the whole program; nothing depends on [what a program can observe about itself](limitations.md#what-a-program-can-observe-about-itself); libraries pass only their own keyword arguments; a name that is put together at run time does not name the symbol.
[hazards.md](hazards.md) answers each hazard, with test cases.

## Names that pytest looks up

pytest finds tests, hooks and fixtures by their names, as other frameworks find what they need, so changing such a name is accepted.
The warning `framework-may-use` says what pytest will no longer find, or will now find:

- a function that is or becomes `test*`, a class that is or becomes `Test*` (or what `python_functions` and `python_classes` say in a configuration file of pytest; unless it is based on `TestCase`, which pytest collects by its base), and a hook or another name that pytest reads, such as `pytest_configure`, `pytestmark` or `setup_module`;
- a function that may be a fixture, and each parameter of a test, hook or fixture that has its name: these parameters are not renamed, and neither are strings such as in `usefixtures("db")`;
- a parameter of a test, hook or fixture, since pytest passes a fixture or an argument of `parametrize` by that name.

See the [limitations](limitations.md#rename) for what counts as a fixture.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- Attributes other than the [methods](#methods) and [instance attributes](#instance-attributes) above: anything else reached with `obj.name` other than a workspace module, and every other name bound in a class body (`attribute-not-supported`).
- Builtins, names from outside the workspace, modules (`import m` binds the module name; write `import m as k` first), and names that are not defined (`not-renameable`).
- A new name that is not an identifier, is a keyword, or is not NFKC-normalized (`invalid-identifier`).
  Soft keywords (`match`, `case`, `type`, `_`) are accepted when the result still parses and binds the same.
- Dunder names, and names that unittest looks up (`runtime-protocol-name`), and private names that start with two underscores, which Python mangles (`private-name`), as the old or the new name.
- A name that an entry point or a logging configuration mentions as a word together with the first part of the name of its module, such as `main` for `pkg.cli:main` in `[project.scripts]` of `pyproject.toml`, since the file does not change and may name it (`runtime-protocol-name`); see the [limitations](limitations.md) for the files that are read.
- A module that other code replaces, as in `pkg.lib = fake`, `setattr(pkg, "lib", fake)`, and `mock.patch("user.lib")` (`dynamic-access-possible`).
- A collision or capture (`binding-would-change`), including a class-body name that is looked up in the class first and then globally.
- A name that a class body looks up, also in a decorator, a default, or an annotation, when the metaclass of the class may have `__prepare__`, whose mapping can answer a name by its spelling (`binding-would-change`).
  The tool follows bases and metaclasses through the workspace and the standard library, so a class with a base of any other package counts.
  What a method's own body reads is not affected.
- A `compile(...)` that is a whole statement is ignored, because its code object is dropped and can never run.
- Code that may use the name by its spelling (`dynamic-access-possible`): `eval`, `exec`, and `compile` in the name's scope, `locals()` and `vars()` in the same scope, `globals()` and `from m import *`, `sys.modules` for module-level names, `importlib.import_module` and `__import__` where they [may reach the name](limitations.md#module-objects-from-strings), `getattr`, `setattr`, `hasattr`, and `delattr` with the old name as a string, and `module.__dict__`.
- Source text the program can see (`string-names-symbol`): a name in a template string's interpolation, an `=` field of an f-string that cannot be rewritten, and a string annotation that contains the name, or another string that reaches a type position ([names in strings](#names-in-strings)).
  `f"{qq=}"` is rewritten to `f"qq={zz!r}"` so that its output stays the same.
- A module-level name that a file may import, or reach through an imported package, by a shorter module name, as pytest allows when a directory above the module is an import root: `from helpers import name` for `tests/helpers.py` (`module-may-have-another-name`).
- A name of a file whose module name is that of a built-in or frozen module of Python, such as `time.py`, when the workspace imports that module: Python finds its own first (`module-may-have-another-name`).
- A name reached through a module name that may mean another file of the workspace after a change to the import path: `sys.path.insert(0, "lib")` makes `import helper` find `lib/helper.py` first; see [limitations](limitations.md) for what counts as a change (`module-may-have-another-name`).
- A module-level name that a file imports from two modules in the same block, `from a import f` and then `from b import f`, since renaming one would rename the other (`not-renameable`).
- A module-level name, or a keyword with the parameter's name, on an object that is not known, where the workspace makes modules from files with `importlib.util.module_from_spec`, `exec_module`, `pydoc.importfile`, or similar functions (`dynamic-access-possible`, `parameter-keyword-use-possible`).
- A module-level name that such a type or a runtime-checkable protocol looks for, where the module is used as a value, as in `isinstance(lib, Plugin)` (`dynamic-access-possible`).
- A global of a package's `__init__` that has the name of a submodule of the package, before or after the rename (`binding-would-change`): any entry of the package's directory with the name counts, such as a directory of data files, and so does every name where the workspace mentions `__path__`.
- A keyword argument whose callee cannot be determined (`keyword-callee-unknown`), and parameters that may be passed by keyword (`parameter-keyword-use-possible`).
- A parameter of a method that Python calls with keywords that the program spells elsewhere (`parameter-keyword-use-possible`): `__init_subclass__` when the workspace creates a class with keywords other than by a class statement, as `type("C", (Base,), {}, flag=1)` and `types.new_class` do; `__new__` when the workspace has `__getnewargs_ex__`, `__reduce__`, `__reduce_ex__`, or `copyreg.__newobj_ex__`, whose keywords `copy` and `pickle` pass; and `__replace__`, which `copy.replace` calls with the keywords of its caller.
  These are derived from the running Python by `tests/test_protocols_calling_with_keywords.py`.
- An `__all__` that is built in some other way, or that a star import reads and [other code may change](#star-imports) (`dunder-all-not-analyzable`).

## Command

```shell
riktig-py rename --workspace . --file src/order.py --at 12:5 --new-name count
```

See [the command line](command-line.md) for the options every command accepts.
