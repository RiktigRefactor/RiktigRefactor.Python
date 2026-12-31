# Effects, and who can see them

A refactoring changes the program in a few basic ways: a name is bound later, code runs in another function, a class gets a member.
Each of these has observers that no reference names: a string that is evaluated later, a library that asks which module calls it, a base class that looks a member up on `self`.
This page lists the effects, the one place that knows the observers of each, and what the [adversarial passes](hazards.md#adversarial-passes) of 2026-12-30 showed about the design.

## The effects

Each effect has one checker, in a shared module.
A refactoring that has the effect asks that checker, and has no list of observers of its own.
`tests/test_effects_are_checked.py` holds this table as data, and fails when a refactoring stops asking.

| Effect | Who can see it | The checker | Refactorings that have it |
|---|---|---|---|
| A global of a module is bound later, or under another name, or not at all | A string that is evaluated as a type; an annotation that `from __future__ import annotations` keeps as text; the string by which pickle finds an object; unittest, by names such as `load_tests`; code that reaches the namespace by spelling; the class of the module | `strings_as_types.py`, `names_given_to_factories.py`, `names_of_test_frameworks.py`, `dynamic_access.py` | Rename; Extract Non-capturing Lambda / IIFE of statements at module level; the moves; Inline Function |
| A module gets a global | Any text that spells the name, also in bytes; code that lists the names of the module | `spelled_names.py`, `names_set_from_outside.py` | Extract Method, Extract Constant, Move to Module Level |
| Code runs in another function | What reads the frame of its caller (`locals`, `super()`); what asks which module calls it (`namedtuple`, `Enum`, `TypeVar`), which is the `__module__` of the function; the builtins, which a function gets when its `def` runs | `dynamic_access.py`, `callers_module.py` | The three extractions, Inline Function, Introduce Parameter |
| Code runs in another module | The same, and the globals, the `__future__` imports and the doctests of the module | `callers_module.py`, `names_set_from_outside.py` | Move Static Member, Move to Module |
| A class gets or loses a name | A base class of Python that looks the name up on `self`; a library that gets the class or an object of it; `__slots__` and `__match_args__` | `names_of_standard_bases.py` (derived from the running Python), `objects_given_to_libraries.py` | Move Static Member, Rename of a method, Make Method Static, Convert to Instance Method |
| The workspace gets a file | Code that lists the files of a directory or the modules of a package | `listed_files.py` | Move Static Member and Move to Module with `createTarget` |

## What the design assumed, and what was false

The four passes of 2026-12-30 found 23 ways to change behavior.
They come from five assumptions of the design, and each fix below was made where the assumption is, and not at the program that showed it.

### Checks belong to refactorings

- Assumed: each refactoring knows what can go wrong with it, so it holds its own checks.
- False because: the observers belong to the effect.
  Annotations kept as text broke Rename and Extract Non-capturing Lambda / IIFE; pickle by module and name broke Extract Non-capturing Lambda / IIFE, Extract Method and Move Static Member, though Rename had refused it since 2026-12-26.
  A fix in one refactoring left the others open.
- Wished: one checker for each effect, and a table of which refactoring has which effect, as above.
  A new observer is then added once.
- Done now: `callers_module.py` and `listed_files.py` are such checkers, and the extractions, both moves, Inline Function and Introduce Parameter ask the first.
  `names_given_to_factories.py` and the annotations kept as text in `strings_as_types.py` answer for Extract Non-capturing Lambda / IIFE as for Rename.
  The test of the table is there.
- Left: the first row is still four modules that each refactoring calls one by one, and Move Static Member does not ask two of them; see [TODO.md](../TODO.md).

### A list of the known observers is enough

- Assumed: the ways to observe an effect can be listed, and what is not on the list is safe.
- False because: such a list is a deny-list, and the [principle](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/correctness-and-refusal-principles.md) is to accept only what is proven.
  `super` was found by its spelling and not as `builtins.super`; `module.__dict__` counted as a namespace and `function.__globals__` did not; the string `'LIM'` named a member and `'LIM b'.split()` did not.
- Wished: where the question is "can anything else see this", the answer is no only with a proof: nothing in the workspace spells the name, or the value is written out as literals.
- Done now: the builtins of a new function count as the same only when the workspace spells `__builtins__` nowhere; `__slots__` and `__match_args__` must be written out; `__globals__` of anything is the namespace of any module; a zero-argument `super` is found through `uses_of`, under any name.
- Left: `uses_of` itself is a list of paths, which is right for functions of Python, but each list of paths is written by hand.
  Getting a function through an object, as `type(super())()` does, is not seen.

### What a base class of Python looks up is known by hand

- Assumed: a base class from the standard library is harmless when a call of it looks up nothing on its arguments.
- False because: that answers another question.
  A base class looks names up on `self`: `json.JSONEncoder` reads `item_separator`, `Enum` calls `_missing_`, and Python reads `code` of a `SystemExit`.
  The table that answers it, `names_of_standard_bases.py`, is derived from the running Python by a test, but only Rename of a method asked it.
- Wished: every list about Python is derived by a test, and there is one for each question.
- Done now: `objects_given_to_libraries.py` asks the derived table about every base class, also a builtin one; this alone closed 89 of the 191 attacks on Move Static Member.
  `tests/test_callers_module.py` derives which modules ask for the module of their caller.
- Left: the lists in `listed_files.py` and the functions in `callers_module.py` are written by hand, and the functions that ask from C (`TypeVar`, `sentinel`) cannot be found by reading source.

### A new function is the same place to run code

- Assumed: code that moves into a new function sees the same world, apart from its local variables, the frame, and `super`.
  The safety argument never said so, and so nothing checked it.
- False because: a function object has its own `__module__`, its own builtins, and a time when its `def` runs.
  `functools.wraps` changes the `__module__` of every wrapper, which `namedtuple` reads; a module that rebinds `__builtins__` or `__name__` gives a later `def` other ones.
- Wished: the safety argument of each refactoring lists what it assumes about the place where code runs, and each line has a checker or an entry in [limitations.md](limitations.md).
  An attacker gets that list, and attacks the assumptions instead of finding them.
- Done now: the row "Code runs in another function" above is that list for the extractions, with its two checkers.
- Left: a class or function that the moved code defines also records its module ([TODO.md](../TODO.md)); state kept on a function object when its module runs twice under two names.

### A scope has the names that its statements bind

- Assumed: the semantic model knows what a name means from the bindings in the source.
- False because: a module and a class look a name up when the code runs, and fall through to the globals and the builtins; and a class or a module gets names from elsewhere.
  `filter = list(filter(None, rows))` at module level reads the builtin; an annotation in a class (Python 3.14 and later) looks in the class when it is evaluated, after a decorator has set attributes; the body of an `Enum` starts with `_generate_next_value_`; a module whose class has a property answers that name first.
- Wished: for a module and a class, the model says "this binding, or what is found after it", and "these names, and what is set later", and every refactoring has to deal with both.
- Done now: a read at module level before the selection assigns the name is a read of something else, and refused; Rename refuses where the workspace sets an attribute with the old or the new name and an annotation in a class reads it, where an object gets another class, and for `_generate_next_value_`.
- Left: the model itself is unchanged, so each of these is a check in Rename or in the extraction, not a property of every occurrence.

## Why no pass was clean from round 18 to round 32

Each pass got fixes for the programs that it found, in the refactoring that it attacked.
The observers of an effect were then found one at a time, and again for the next refactoring.

What changes that:

1. A finding is filed under its effect, and fixed in the checker of that effect, for every refactoring in the table.
1. A question about absence is answered with a proof, or refused.
1. A list about Python is derived by a test.
1. The brief of a pass gives the attacker this page, so that a round goes at an assumption or an effect that has no checker yet.
1. The row of a pass in [hazards.md](hazards.md#adversarial-passes) counts the findings by effect, which shows whether an effect is still open.
