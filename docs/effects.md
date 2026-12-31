# Effects, and who can see them

A refactoring changes a program in a few basic ways, and each has observers that no reference names, such as a string evaluated later or a base class that looks a member up on `self`.

## The effects

Each effect has one checker, in a shared module; a refactoring that has the effect asks it, and keeps no list of observers of its own.
`tests/test_effects_are_checked.py` holds this table as data.

| Effect | Who can see it | The checker | Refactorings that have it |
|---|---|---|---|
| A global of a module is bound later, or under another name, or not at all | A string that is evaluated as a type; an annotation that `from __future__ import annotations` keeps as text; the string by which pickle finds an object; unittest, by names such as `load_tests`; code that reaches the namespace by spelling; the class of the module | `strings_as_types.py`, `names_given_to_factories.py`, `names_of_test_frameworks.py`, `dynamic_access.py` | Rename; Extract Non-capturing Lambda / IIFE of statements at module level; the moves; Inline Function |
| A module gets a global | Any text that spells the name, also in bytes; code that lists the names of the module | `spelled_names.py`, `names_set_from_outside.py` | Extract Method, Extract Constant, Move to Module Level |
| Code runs in another function | What reads the frame of its caller (`locals`, `super()`); what asks which module calls it (`namedtuple`, `Enum`, `TypeVar`), which is the `__module__` of the function; the builtins, which a function gets when its `def` runs | `dynamic_access.py`, `callers_module.py` | The three extractions, Inline Function, Introduce Parameter |
| Code runs in another module | The same, and the globals, the `__future__` imports and the doctests of the module | `callers_module.py`, `names_set_from_outside.py` | Move Static Member, Move to Module |
| A class gets or loses a name | A base class of Python that looks the name up on `self`; a library that gets the class or an object of it; `__slots__` and `__match_args__` | `names_of_standard_bases.py` (derived from the running Python), `objects_given_to_libraries.py` | Move Static Member, Rename of a method, Make Method Static, Convert to Instance Method |
| The workspace gets a file | Code that lists the files of a directory or the modules of a package | `listed_files.py` | Move Static Member and Move to Module with `createTarget` |

## Lessons of the adversarial passes, and what is left

- A finding belongs to its effect: fix it in that checker, for every refactoring in the table, not at the program that showed it.
- A list of known observers is a deny-list; "can anything else see this" is no only with a proof, else refuse.
- Derive lists about Python with a test.
- Moved code runs in another place: its function has its own `__module__`, builtins, and `def` time.
- A module or class looks names up at run time and gets names from elsewhere.
- Give an attacker this page, to aim at assumptions and effects without a checker; count findings by effect.

Still open:

- The first row is four modules that each refactoring calls one by one.
- Some lists of paths are written by hand (`uses_of` callers, `listed_files.py`, `callers_module.py`), and a function got through an object, as `type(super())()`, is not seen.
- Moved classes and functions record their module; a module run twice under two names keeps separate function state.
- The semantic model does not express "this binding, or what is found later" for modules and classes, so each refactoring checks it.
