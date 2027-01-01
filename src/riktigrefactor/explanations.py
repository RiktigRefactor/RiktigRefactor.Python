"""Every refusal and warning code, with what `explain-refusal` and the MCP tool `explain_refusal` say about it.

This is the one list of codes. Codes are stable, and messages may change. A new code is added here (tests/test_explanations.py
fails until it is) and listed in the release notes, and a new warning code is classified in warning_kinds.py too.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from riktigrefactor.batch_switch import BATCH_IS_ON


@dataclass(frozen=True)
class Explanation:
    meaning: str
    """What the tool found, and why going on could change behavior."""
    next_steps: tuple[str, ...]
    """What the caller can do, most useful first."""
    example: str | None = None


EXPLANATIONS: dict[str, Explanation] = {
    "no-symbol": Explanation(
        "There is no symbol at the cursor.",
        (
            "Put the cursor on the name or keyword itself; give a `selectionPattern` whose one group is that token, and leave out the line and column.",
        ),
    ),
    "invalid-selection": Explanation(
        "The selection is not one the refactoring accepts.",
        (
            "Check what the refactoring's location must cover (the whole expression, whole statements, or a name).",
            "Give a `selectionPattern` whose one group is the whole target, and leave out the line and column.",
        ),
    ),
    "selection-pattern-mismatch": Explanation(
        "The code at the location is not what `selectionPattern` describes.",
        (
            "Leave out the line and column, and let `selectionPattern` with one group find the location.",
            "Or correct the line and column to one of the places that the message lists. Do not loosen the regex.",
        ),
    ),
    "invalid-selection-pattern": Explanation(
        "`selectionPattern` is not a Python regular expression, or has more than one capturing group, or has none when it alone gives the location.",
        (
            "Write a Python regular expression with exactly one capturing group around the target, and `(?:...)` for every other group.",
            "Escape `(`, `.`, `[` and other regex characters.",
        ),
    ),
    "pattern-not-found": Explanation(
        "A location given only by `selectionPattern` matches nowhere in its file.",
        (
            "Check `file`, and write the pattern from the code as it is now; `.` matches line breaks, and `^` and `$` match at each line.",
        ),
    ),
    "pattern-ambiguous": Explanation(
        "A location given only by `selectionPattern` matches more than once in its file.",
        (
            "Add the code before or after the target to the pattern, outside the group, so that it matches once.",
        ),
        "# The pattern `total = (price)` matches twice:\ntotal = price\nsubtotal = price\n# Add context before the group: `^total = (price)`.\n",
    ),
    "file-not-parseable": Explanation(
        "A file of the workspace does not parse, or parses but does not compile, such as a type parameter without a default after one with a default.",
        (
            "Fix the syntax error in the file that the message names, or choose the version of Python that the project runs on (`--python`, or `python` in a request).",
        ),
    ),
    "python-version-needed": Explanation(
        "riktig-py parses and checks code as one version of Python does, and nothing says which: the request has no option `python`, the project has no setting, and `requires-python` or its like is absent, allows several versions, or cannot be read; or two projects in the workspace name different versions. A change that is correct on one version can fail on another. It is not checked on the others.",
        (
            "Set the option that the suggestion gives, such as `--python 3.9` (`python` in a request), with a version that the project runs on; the lowest is usually the best choice.",
            'Or save it for the project: `[tool.riktig]` with `python = "3.9"` in `pyproject.toml`, or only `python = "3.9"` in a file `riktig.toml` in the workspace root.',
        ),
    ),
    "python-not-available": Explanation(
        "riktig-py has to run with the version of Python that the project is checked against, and found none of that version, or cannot run on it.",
        (
            "Install that version, such as with `uv python install 3.9`, or set the environment variable `RIKTIG_PYTHON` to the path of one.",
            "For Python 3.5 and 3.6, install riktig-py from npm: the PyPI package needs Python 3.7 or later.",
            "Or choose another version that the project runs on, with `--python` (`python` in a request).",
        ),
    ),
    "nested-too-deeply": Explanation(
        "A file of the workspace has code that is nested too deeply to analyze, such as an `if` statement with hundreds of `elif` clauses. The command line analyzes much deeper code than a caller of the library, which has the recursion limit of its own thread.",
        (
            "Use the command line, which analyzes deeper code.",
            "Or split the deeply nested code by hand first, and say that nothing has checked that change.",
        ),
    ),
    "unsupported-encoding": Explanation(
        "A file of the workspace is not UTF-8, or a comment that names another encoding would become one of the first two lines, where Python takes it for a declaration.",
        (
            "Save the file as UTF-8 as a separate change.",
            "Or keep the comment that names an encoding off the first two lines.",
        ),
    ),
    "ambiguous-module-name": Explanation(
        "Two files of the workspace have the same module name, such as `a.py` and `src/a.py`; or some files use the directory `src` as a package (`import src.a`) and others as an import root (`import a`).",
        (
            "Point `--workspace` at a directory where each module name belongs to one file.",
            "Or make the imports of `src` consistent.",
        ),
    ),
    "unsupported-scoping": Explanation(
        "The scope analysis cannot model a construct, or disagrees with CPython's symbol table. Extract Method: the selection uses a type parameter of the generic function or class around it, which the new function at module level could not see.",
        (
            "Select code that does not use the construct that the message names, or report it as an issue if the code is ordinary.",
        ),
    ),
    "not-implemented": Explanation(
        "The refactoring is not implemented yet.",
        (
            "Run `riktig-py --help` or call `list_refactorings` for what the tool can do; make another change by hand only after telling the user that nothing checks it.",
        ),
    ),
    "experimental-refactoring": Explanation(
        "The refactoring is [experimental](docs/command-line.md#experimental-refactorings), and the request does not have the option `experimental` (`--experimental` on the command line).",
        (
            "Ask the user, then add the option `experimental` (`--experimental`), review the diff, and run the tests.",
        ),
    ),
    "module-may-have-another-name": Explanation(
        "Rename, Extract Non-capturing Lambda / IIFE, Extract Method, Move to Module, Move Static Member, Extract Object from Arguments, Reorder Parameters, Replace Duplicate Function, Inline Function, and Convert to Instance Method: a file imports the module, or a package that holds it, by a shorter name than the workspace gives it, as pytest allows when a directory above it is an import root (`tests/helpers.py` imported as `helpers`), or imports a built-in or frozen module of Python that has the name of the file (`time.py`), and that import may reach the name. Any of them: an import may mean the module, or another file with the same module name that is next to a script, and the script runs the import. Any of them: a link to a directory (a symbolic link, or a junction on Windows) gives the module another path, and so another name, and an import by that name may reach the name. Move Static Member and Move to Module: a file would gain an import of the target, and every import that could show its module name is relative, or the file may run as a script, from whose directory that name does not work, or some file imports the file that would gain the import, or its package, by a shorter name.",
        (
            "Set the workspace root to the directory that the imports are written from.",
            "Or make the imports of the module consistent (one name for one file) as a separate change.",
            "Or rename a file that has the same name as a module of Python or as another file.",
        ),
    ),
    "unsupported-position": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection is where a lambda or def cannot go or would change meaning: in an f-string, a match pattern, an annotation, a definition with type parameters, the slices of a subscript, the callee of a call with keyword arguments, or part of an expression that Python may compute once when it compiles, such as `(1000, 2)` or `'ab' * 2 + 'c'`; or it has a bare `raise` and is in an `except*` clause. Extract Method accepts the body of a generic function or class, but not its type parameters, annotations, or defaults.",
        (
            "Select an expression or statements outside the f-string, pattern, annotation, or other place that the message names.",
            "Select the whole larger expression instead of a part of it.",
        ),
    ),
    "non-local-control-flow": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection contains a `break` or `continue` that leaves it, or a `return` although a path can go on after the selection and the function's body does not end there. Extract Generator: the selection contains any `return` of the function.",
        (
            "Widen the selection to include the whole loop, or narrow it to leave out `break`, `continue`, or `return`.",
            "For a `return`, select statements that return or raise on every path, or to the end of the function's body.",
        ),
        "# Refused: selecting only the `if` leaves `break` without its loop.\nfor item in items:\n    if item is None:\n        break\n# Select the whole `for` statement.\n",
    ),
    "unreachable-code-in-selection": Explanation(
        "Extract Non-capturing Lambda / IIFE: only code that never runs, after a `return` or `raise`, reads a variable from outside the selection, so it would not be passed and the name would mean another variable.",
        (
            "Leave the code after `return` or `raise` out of the selection, or delete it first.",
        ),
    ),
    "yield-in-selection": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection contains `yield` or `yield from`.",
        (
            "Leave the `yield` out of the selection, or use `extract-generator`, which is experimental.",
        ),
    ),
    "await-in-selection": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection contains `await`, `async for`, `async with`, or an async comprehension.",
        ("Leave the `await`, `async for`, or `async with` out of the selection.",),
    ),
    "super-or-class-cell": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection uses `super` in a class or `__class__`. Split Variable: the variable is the first parameter of a function that uses `super` or `__class__`, as zero-argument `super()` reads it.",
        (
            "Leave `super` and `__class__` out of the selection; for Split Variable, choose another variable.",
        ),
    ),
    "dynamic-class-namespace": Explanation(
        "Extract Non-capturing Lambda / IIFE: an expression is in a class body whose namespace the analysis cannot fully see: the class has a keyword such as `metaclass=` or a base that is not a builtin or a plain class of the file, the body uses `locals`, `vars`, `eval`, `exec`, or `dir`, or the expression reads a name that Python puts in the class body, such as `__qualname__`, `__module__`, `__doc__`, or `__firstlineno__`.",
        ("Select the expression inside a method instead of the class body.",),
    ),
    "dynamic-scope-access": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection uses `locals`, `vars`, `globals`, `eval`, `exec`, or `dir`; or statements are in a function that uses them; or in a module that uses names by spelling; or the selection can call one of these, or `super`, under another name, or it can call a function of the workspace that reads `f_locals`; or a variable that it shares with a nested function would be copied where code uses `__closure__` or `cell_contents`; or statements assign module variables that code they run could read by spelling, as `unittest.main` does; or the selection calls `namedtuple` or another function that asks which function calls it, for the module of the class that it makes. Extract Method also: the workspace spells `__builtins__`, so a function that is defined at another time could get other builtins.",
        (
            "Leave the call of `locals`, `vars`, `globals`, `eval`, `exec`, or `dir` out of the selection and out of the function around it, or select code in another function.",
        ),
    ),
    "nonlocal-or-global-write": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection contains a `global` or `nonlocal` declaration, or assigns a module global or a variable of an enclosing function from inside a function.",
        (
            "Select code that does not declare or assign a global or an outer variable, such as only the expression on the right of the assignment.",
        ),
    ),
    "walrus-crosses-boundary": Explanation(
        "Extract Non-capturing Lambda / IIFE: an expression assigns a variable with `:=`, which the lambda would bind itself.",
        (
            "Select whole statements that include the `:=` and the later reads, or an expression without `:=`.",
        ),
    ),
    "deletes-outer-variable": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection deletes a variable that exists outside it.",
        ("Leave the `del` out of the selection.",),
    ),
    "expression-is-assignment-target": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selected expression is assigned to or deleted, so it is not a value.",
        ("Select the value on the right of the assignment, or the whole statement.",),
    ),
    "possibly-unbound-variable": Explanation(
        "Extract Non-capturing Lambda / IIFE: a variable that the selection needs, or that it assigns only on some paths and the function reads afterwards, might not be assigned, or an earlier iteration of a loop may have deleted it, so passing it would fail earlier; or an `except ... as name` clause of the selection unbinds a variable that would be returned. A `with` statement counts as possibly suppressing an exception, so what its body assigns as possibly unassigned after it, unless each of its context managers is a call of the builtin `open`, whose file lets every exception go on, and nothing in the workspace may bind or replace `open`.",
        (
            "Widen the selection to include where the variable is assigned.",
            "Or assign the variable on every path before the selection, as a separate change that you check.",
        ),
        "# Refused: `discount` is assigned only on one path before the selection.\nif member:\n    discount = 10\napply(discount)\n# Select the `if` together with the call.\n",
    ),
    "writes-lost-on-exception": Explanation(
        "Extract Non-capturing Lambda / IIFE: the statements assign a variable the function reads afterwards, inside a `try` body, a `try` that has a finally clause, or a `with` body that could observe the assignments an exception would lose, and an exception can leave the selection after an assignment. Not when every statement after the first assignment only copies constants and local variables of the function, so it cannot raise (a global or a builtin may be missing), nor when the `try` has no finally clause and each except clause only returns or raises, reading no variable that the selection assigns, and nothing around the `try` can observe either. A `with` statement whose context managers are all calls of the builtin `open`, which nothing in the workspace may bind or replace, cannot observe a lost write. The same for statements that return: a `finally` clause runs after the `return`, and sees the variables as they were before.",
        (
            "Select the whole `try` or `with` statement, or only the statements before the first assignment, or only the expressions.",
        ),
    ),
    "truth-test-count-changes": Explanation(
        "Extract Non-capturing Lambda / IIFE, Extract Method, Extract Variable, and Introduce Parameter: the expression is `and`, `or`, a chained comparison, or `not` or a conditional expression around one, and it is a condition (of an `if`, `elif`, `while`, `assert`, conditional expression, comprehension, or `match` guard) or an operand of `and`, `or`, or `not`, which Python tests by jumping; as a value, the operand that decides it would be tested for truth twice, and that operand is not proven to be a bool or another plain value. `allowRepeatedTruthTests` lifts it for Extract Method and Extract Variable. Inline Function: the function returns such an expression, and the call is such a condition. Split And-Condition and Join Nested Ifs, with Python 3.5 and 3.6 only: an operand may be neither a bool nor a constant, and these versions may test it once or twice. Introduce Guard Clause, with these versions only: the same for a condition with `and` or `or` that would be negated. Simplify Constant Condition: Python 3.5 or 3.6 may test an operand before the constant twice.",
        (
            "Select the whole statement that has the condition, or one operand.",
            "After asking the user, `allowRepeatedTruthTests` tests the operand twice, which only an object with its own `__bool__` or `__len__` can notice.",
        ),
    ),
    "closure-captures-variable": Explanation(
        "Extract Non-capturing Lambda / IIFE: a function created in the selection uses a variable that changes (assigned again, in a loop, or deleted, or bound by `except ... as`), so a copy could go stale; or one that the selection assigns in each iteration of a loop around it, so that the iterations would no longer share it.",
        (
            "Include where the variable changes in the selection, or leave the nested function or lambda out.",
        ),
    ),
    "closure-observes-written-variable": Explanation(
        "Extract Non-capturing Lambda / IIFE: a function defined outside the selection, or code that runs late like one (a generator expression, a type alias, a bound or default of a type parameter), uses a variable that the selection assigns, and could run during it, or see only some of its writes when an exception leaves it, such as `NameError` for a global that may be unbound or `ValueError` for unpacking. With a `return` in the selection, also when the selection cannot run other code, because nothing is assigned back.",
        (
            "Include the function or generator that uses the variable in the selection, or leave the assignments out.",
        ),
    ),
    "variable-written-by-closure": Explanation(
        "Extract Non-capturing Lambda / IIFE: a nested function, or a generator expression with `:=`, assigns a variable that the selection uses, so a copy could have another value.",
        (
            "Include the nested function that assigns the variable in the selection, or select code that does not use the variable.",
        ),
    ),
    "declaration-escapes": Explanation(
        "Extract Non-capturing Lambda / IIFE: the statements define a function or class that the rest of the function uses (at module level, any); or, at module level, contain an annotated assignment, or a `from __future__` import, or an import that is or may be lazy (`__lazy_modules__`), or assign a variable that such an import binds; or only their annotation `x: int` makes `x` a local variable, or only they bind a variable that the rest of the function uses and that is not returned (Extract Method too).",
        (
            "Widen the selection to include every use of what it declares, or leave the declaration out of the selection.",
        ),
    ),
    "statements-in-class-body": Explanation(
        "Extract Non-capturing Lambda / IIFE: the statements are directly in a class body, where a def would become a method; select an expression instead.",
        ("Select an expression instead of statements.",),
    ),
    "docstring-in-selection": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection includes a docstring, which would stop being one.",
        ("Start the selection after the docstring.",),
    ),
    "module-variable-visible-elsewhere": Explanation(
        "Extract Non-capturing Lambda / IIFE: module-level statements assign a variable that a function or another module also uses, or could through `__main__`, and the statements could run code that sees it; or they assign a name that the import system uses (a dunder name, or that of a submodule), that an annotation kept as text or a string used as a type names, that pickle looks an object up by, or that unittest looks for, such as `load_tests`.",
        ("Select an expression instead, or statements inside a function.",),
    ),
    "syntax-not-supported": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection contains, or is inside, syntax that is not on the [allow-list](src/riktigrefactor/extract_iife_allow_list.py), such as syntax of a later version of Python. Rename and Reorder Parameters: a file of the workspace has syntax that is not on the [allow-list](src/riktigrefactor/rename_allow_list.py). Move Static Member: the method, or the body of the source or target class, has syntax that is not on the [allow-list](src/riktigrefactor/move_static_member_allow_list.py), either class has type parameters, or an import of either module is or may be lazy.",
        (
            "Select code without the syntax that the message names, or report it as an issue.",
        ),
    ),
    "parameter-would-capture": Explanation(
        "Extract Non-capturing Lambda / IIFE: in a class body, a function or comprehension in the selection reads a global that has the name of a class variable that would become a parameter.",
        ("Rename the class variable or the global first, so that they differ.",),
    ),
    "star-import-in-selection": Explanation(
        "Extract Non-capturing Lambda / IIFE: the selection contains `from m import *`.",
        ("Leave the star import out of the selection.",),
    ),
    "no-enclosing-function": Explanation(
        "Extract Method: the selection is not inside a function or lambda: it is at module level or in a class body, or in a default value, decorator, or comprehension there.",
        (
            "Select code inside a function; at module level, use `extract-iife` or `extract-variable`.",
        ),
    ),
    "invalid-function-name": Explanation(
        "Extract Method: the new name is not an identifier in NFKC form, or is a keyword or soft keyword.",
        ("Give an ordinary identifier that is not a keyword.",),
    ),
    "function-name-taken": Explanation(
        "Extract Method: the module cannot have a new function with the name: a builtin has it, the file uses it anywhere (also as an attribute or keyword, or in a string that reads as code and spells it in any way, such as a string annotation), another file reads it from the module (in any spelling with the same NFKC form), a submodule has it or may have it (an entry of the package's directory with the name, such as a directory of data files, or any name where the workspace mentions `__path__`), or code may set it on the module.",
        ("Give another name that the file and its importers do not use.",),
    ),
    "function-name-has-a-role": Explanation(
        "Extract Method: the new name is a dunder name, a name that unittest looks up in a module, or a name that a build file mentions with the module.",
        (
            "Give a name that is not a dunder and that test frameworks and build files do not look up.",
        ),
    ),
    "private-name-in-class": Explanation(
        "Extract Method: the selection is in a class and uses a private name such as `__total`, or the new name is one; a class body mangles it, and module level does not.",
        (
            "Rename the private attribute or choose a new name without two leading underscores, or select code that does not use a private name.",
        ),
    ),
    "star-import-may-bind-function-name": Explanation(
        "Extract Method: a star import in the module may bind the new name too (also where its module has the name of a module of the standard library, or may mean another file of the workspace), or a star import of the module would bind it in another module.",
        (
            "Give a more specific name.",
            "Or replace the star import with explicit names, as a separate change.",
        ),
    ),
    "string-would-become-docstring": Explanation(
        "Extract Method: the statements start with a string, which would become the docstring of the new function.",
        ("Start the selection after the string.",),
    ),
    "not-a-nested-function": Explanation(
        "Move to Module Level: the cursor is not on a function that is defined once inside another function.",
        (
            "Put the cursor on the name of a function that is defined inside another function.",
        ),
    ),
    "function-captures-variable": Explanation(
        "Move to Module Level: the function uses a variable of an enclosing function, `super`, or `__class__`.",
        (
            "Pass the captured variable as a parameter first, as a separate change that you check.",
        ),
    ),
    "definition-time-behavior": Explanation(
        "Move to Module Level: a decorator, type parameter, annotation, non-constant default, or mangled private name depends on where the function is defined. Move to Module: a decorator, type parameter, annotation, or non-constant default.",
        (
            "Remove the decorator, annotation, or default that depends on the place, only if the user wants that change.",
            "Otherwise leave the function where it is.",
        ),
    ),
    "function-used-as-value": Explanation(
        "Move to Module Level: the function is used other than by calling it after its definition in the same block. Move to Module: a use is not a call by a name its file defines or imports.",
        (
            "Change the other uses to plain calls first, or leave the function where it is.",
        ),
    ),
    "module-name-taken": Explanation(
        "Move to Module Level: the module cannot have a new global with the function's name, also because unittest looks it up in a module. Move to Module: the target already has or uses the name, or unittest looks it up in a module.",
        ("Choose another target, or rename one of the names first.",),
    ),
    "not-a-simple-assignment": Explanation(
        "Remove Dead Assignment: the cursor is not on the target of a removable `name = value` of a function's local variable. Split Variable: the cursor is not on the target of `name = value` of a function's local variable.",
        (
            "Put the cursor on the name left of `=` in a plain assignment to a local of a function.",
        ),
    ),
    "variable-is-used": Explanation(
        "Remove Dead Assignment: the variable is read, deleted, or declared somewhere.",
        ("Keep the assignment; the value is read, deleted, or declared.",),
    ),
    "value-may-have-effects": Explanation(
        "Remove Dead Assignment: evaluating the value may do something or raise.",
        (
            "Keep the assignment, or keep the value as an expression statement by hand and say that nothing has checked it.",
        ),
    ),
    "not-assigned-once": Explanation(
        "Inline Variable: the variable is not a function's local bound exactly once by a removable `name = value`.",
        ("Run `split-variable` first, so that each name is assigned once.",),
    ),
    "value-not-inlinable": Explanation(
        "Inline Variable: evaluating the value at each use might differ from evaluating it once.",
        ("Keep the variable.",),
    ),
    "use-not-inlinable": Explanation(
        "Inline Variable: a use might run before the assignment, is inside an f-string or template string, is a statement of its own, is what a `with` statement enters where the value is a tuple, or would be part of an expression that Python may compute once when it compiles, such as `(1000, 2)`.",
        ("Keep the variable, or move the use so that it comes after the assignment.",),
    ),
    "not-returned-after-if": Explanation(
        "Return from Each Branch: the cursor is not on a function's local variable in `return name` right after an `if` statement, or on the last assignment of a branch of that `if`; or the `return` shares its line.",
        (
            "Put the cursor on the name in `return name` right after the `if` statement.",
        ),
    ),
    "branch-does-not-assign": Explanation(
        "Return from Each Branch: a branch does not end with `name = value`, `return`, `raise`, or another `if` statement, an `if` statement has no `else`, or no branch assigns the variable.",
        (
            "Make every branch, including an `else`, end with `name = value`, `return`, or `raise` first.",
        ),
    ),
    "variable-used-in-nested-scope": Explanation(
        "Return from Each Branch and Split Variable: a nested function, lambda, class, or comprehension uses the variable.",
        ("Choose another variable.",),
    ),
    "return-inside-try-or-with": Explanation(
        "Return from Each Branch: the `if` statement is inside a `try` or `with` statement, which runs code after the return.",
        ("Leave the code as it is; the `try` or `with` runs code after a `return`.",),
    ),
    "not-a-parameter": Explanation(
        "Replace Parameter with Value: the cursor is not on a parameter of a function defined with `def`.",
        ("Put the cursor on a parameter in the `def` line.",),
    ),
    "parameter-not-removable": Explanation(
        "Replace Parameter with Value: the parameter is `*args` or `**kwargs`, has a default or an annotation, the function has `*args` or `**kwargs`, removing it would leave a lone `*` or `/` or would touch a line continuation, or the body does not start on a line of its own.",
        (
            "Put the body on lines of its own, or choose a plain parameter without a default or annotation.",
        ),
    ),
    "calls-not-traced": Explanation(
        "Replace Parameter with Value, Introduce Parameter, and Remove Unused Returned Value: the function may be called where the tool cannot see it: it is a method, a lambda, decorated, bound more than once, used as a value, or reachable by its spelling. Reorder Parameters: the same, or a class body looks the function up and its metaclass may answer the name, or a file imports `__main__`.",
        (
            "Change the uses that the message names to direct calls first.",
            "Or follow a star import or a computed access by explicit names.",
        ),
    ),
    "call-not-analyzable": Explanation(
        "Introduce Parameter: a call uses `*` or `**` unpacking, does not bind to the parameters, is part of the selection, or has a generator expression as its only argument; or, with `useDefaultValue`, a call passes an argument that the new parameter would take. Replace Parameter with Value: a call uses `*` or `**` unpacking, passes arguments that do not bind to the parameters (so it raises), or has the argument in parentheses or next to a line continuation. Reorder Parameters: a call uses unpacking, does not bind, passes a private name (`__x=`) by keyword, or is where the program can see its source text: in an f-string with `=`, a template string, an annotation, or a type alias.",
        (
            "Change the call that the message names: pass the arguments without `*` or `**`, outside f-strings and annotations.",
        ),
    ),
    "invalid-order": Explanation(
        "Reorder Parameters: the names are not exactly the parameters of the function, the order does not change, a parameter would cross `/`, `*`, or `*args`, or `**kwargs` would not be last, or a parameter without a default would follow one with a default.",
        (
            "Name every parameter exactly once, in an order that keeps `/`, `*`, and defaults valid.",
        ),
    ),
    "not-a-function": Explanation(
        "Reorder Parameters: the cursor is not on the name of a function that the workspace defines with `def`.",
        ("Put the cursor on the name in a `def` line of the workspace.",),
    ),
    "function-not-reorderable": Explanation(
        "Reorder Parameters: a type comment gives the types of the parameters in their order.",
        ("Turn the type comment into annotations first.",),
    ),
    "evaluation-order": Explanation(
        "Reorder Parameters: the arguments of a call would be evaluated in another order, which may matter, and cannot be passed by keyword instead (`allowEvaluationOrderChanges` accepts that); or the call leaves out a parameter that would come before a positional-only one; or default values or annotations would be evaluated in another order, which may matter. Every such call has a reason.",
        (
            "Assign the arguments to variables before the call first (`extract-variable`).",
            "Or, after asking the user, give `allowEvaluationOrderChanges`.",
        ),
    ),
    "argument-values-differ": Explanation(
        "Replace Parameter with Value: some call does not pass the same immutable literal (a string, bytes, number, `True`, `False`, `None`, or `...`) for the parameter, or the function is never called.",
        ("Make every call pass the same literal, or keep the parameter.",),
    ),
    "not-a-for-loop": Explanation(
        "Unroll Loop: the cursor is not on the header of a `for` statement.",
        ("Put the cursor on the `for` keyword.",),
    ),
    "loop-iterable-not-literal": Explanation(
        "Unroll Loop: the loop is not over the builtin `range` with int literals and a step that is not 0, or a tuple or list display of literals; or `range` might be bound in the program or looked up in a class body.",
        ("Loop over `range` with small literals, or a tuple or list of literals.",),
    ),
    "loop-iteration-count": Explanation(
        "Unroll Loop: the loop runs no times or more than 10 times.",
        ("Choose a loop that runs 1 to 10 times.",),
    ),
    "loop-target-not-a-name": Explanation(
        "Unroll Loop: the loop variable is not a single name.",
        ("Choose a loop with a single loop variable.",),
    ),
    "loop-break-or-continue": Explanation(
        "Unroll Loop: a `break` or `continue` belongs to the loop.",
        ("Leave the loop as it is.",),
    ),
    "loop-body-not-supported": Explanation(
        "Unroll Loop: the loop has a `global` or `nonlocal` declaration, or an annotated assignment outside a function.",
        (
            "Leave the loop as it is, or remove the `global`, `nonlocal`, or annotation from its body first.",
        ),
    ),
    "loop-layout-not-supported": Explanation(
        "Unroll Loop: the loop shares a line, its header or `else:` is not alone on one line, its body starts on the header's line, or its body's indentation does not extend the loop's.",
        (
            "Put the header and the body on lines of their own, with consistent indentation.",
        ),
    ),
    "not-a-module-function": Explanation(
        "Convert to Instance Method: the cursor is not on a function defined once with `def` at the top level of the file. Replace Duplicate Function, Move to Module, and Extract Object from Arguments: the function is not defined exactly once by a `def` directly in the file's module (for Extract Object from Arguments, or in a class directly in it, and not a private method or a dunder method other than `__init__`).",
        (
            "Put the cursor on a function that is defined once by a `def` at the top level of its file.",
        ),
    ),
    "condition-not-constant": Explanation(
        "Simplify Constant Condition: the condition is not made only of literals (numbers, strings, bytes, `True`, `False`, `None`, and signed numbers), `not`, `and`, `or`, and `==`, `!=`, `<`, `<=`, `>`, `>=` between literals of the same kind (numbers, strings, bytes, or `None`), and no such part is an operand of `and` or `or` that can go away, as `True` can in `True and a`.",
        (
            "Replace a name in the condition with its value first (`replace-parameter-with-value` or `inline-variable`), or leave the `if`.",
        ),
    ),
    "condition-raises": Explanation(
        "Simplify Constant Condition: evaluating the condition, or a part of it that is made of literals, raises, such as `None < None`.",
        ("Fix the condition as a behavior change in a separate commit.",),
    ),
    "dropped-code-changes-scopes": Explanation(
        "Simplify Constant Condition and Remove Empty Conditional: the code that would be removed is what makes a name that is left local, global, or a variable of an enclosing function (an assignment, import, `del`, `global`, or `nonlocal`).",
        ("Keep the code, or declare the name's scope explicitly first.",),
    ),
    "function-kind-would-change": Explanation(
        "Simplify Constant Condition and Remove Empty Conditional: the code that would be removed has the only `yield` of a function, so it would stop being a generator.",
        ("Keep the branch with the `yield`.",),
    ),
    "class-cell-would-change": Explanation(
        "Simplify Constant Condition and Remove Empty Conditional: the code that would be removed is what makes a class body create `__class__` (zero-argument `super()` or `__class__` in a method) or `__classdict__` (an annotation scope), which the metaclass receives.",
        ("Keep the branch.",),
    ),
    "dropped-annotation": Explanation(
        "Simplify Constant Condition: the code that would be removed has an annotated assignment in a module or class body, whose presence alone sets up the annotations.",
        (
            "Move the annotated assignment out of the dead branch first, if the user wants that change.",
        ),
    ),
    "docstring-would-change": Explanation(
        "Simplify Constant Condition and Remove Empty Conditional: a string would become the first statement of a module, class, or function body, and so its docstring. Introduce Empty Conditional: the statement is the docstring of its function.",
        ("Keep the statement order, or remove the string first.",),
    ),
    "receiver-not-first-parameter": Explanation(
        "Convert to Instance Method: the receiver is not the function's first positional parameter, or it has a default.",
        (
            "Run `reorder-parameters` to make the receiver the first parameter, without a default.",
        ),
    ),
    "definition-changes-in-class": Explanation(
        "Convert to Instance Method: a decorator, annotation, type parameter, non-constant default, private name, `super`, or `__class__` would behave differently in the class body.",
        (
            "Remove the decorator, annotation, or default that would mean something else, only if the user wants that.",
        ),
    ),
    "call-not-convertible": Explanation(
        "Convert to Instance Method: a use of the function is not a call that passes `self` of a method of one class as its first positional argument and binds its arguments without error, or the function is never called. Extract Object from Arguments: a use is not a call that binds to the parameters, unpacks nothing, and writes at least one grouped argument, all next to each other; or it calls the function through something other than its name, a `from` import of it, or a name bound only by an import of its module; or, for a method, a use of an attribute with its name is not `self.method(...)` in a method of its class; or, for `__init__`, the class defines `__new__` or `.__init__` is used other than as `super().__init__`. Make Method Static: a use of the method is not a call on `self` in the file of the class, unpacks `*` or `**`, would raise `TypeError`, passes a keyword named like the receiver, is in a scope that binds the class name, or is next to parentheses, or has a comment or line break before the name of the method.",
        (
            "Change the uses that the message names to plain calls with explicit arguments, then retry.",
        ),
    ),
    "not-an-instance-method": Explanation(
        "Make Method Static: the cursor is not on a method defined once in a class at the top level of the file, or on a `self.method` call of it; or the method has a decorator, is a special method, has no first positional parameter without a default, or is bound or used by its name in the class body.",
        ("Put the cursor on a plain method, or on a `self.method` call of it.",),
    ),
    "receiver-name-taken": Explanation(
        "Make Method Static: the new receiver name is not a plain identifier, the method already uses it, or the receiver is used inside an f-string or template string.",
        ("Give another `receiverName`.",),
    ),
    "method-uses-class-context": Explanation(
        "Make Method Static: the body uses `super` or `__class__`.",
        ("Keep the method.",),
    ),
    "staticmethod-not-builtin": Explanation(
        "Make Method Static and Move Static Member: the module or class binds `staticmethod`, or the file has a star import.",
        ("Rename what binds `staticmethod`, or remove the star import, first.",),
    ),
    "not-a-static-member": Explanation(
        "Move Static Member: the cursor is not on a class attribute assigned once with `=`, or a `@staticmethod` with no other decorator, in a class at the top level of the file, or on a use of one as `Class.name`; or the name is bound more than once in the class.",
        (
            "Put the cursor on a `@staticmethod` or a constant class attribute that is bound once.",
        ),
    ),
    "target-not-usable": Explanation(
        "Move Static Member: the target is not a class defined once at the top level of its module, is a package, is the source class, is in a module that is not in the workspace (`createTarget` creates a missing module, but not a missing class in an existing one; the refusal suggests it), is defined in this file after the source class, or its body is laid out differently from the source's.",
        (
            "Choose a class defined once at the top level of a module, or give `createTarget` for a missing module.",
        ),
    ),
    "member-name-taken": Explanation(
        "Move Static Member: another class body binds the name, the target class reads the name in its own scope (in its body, a decorator, a default, or an annotation), a class pattern matches an attribute with that name, or a new import of a submodule would bind a name that its package uses for something else, or a file that uses the member already uses the target class's name for something else, or other code sets or looks for that name on the file's module.",
        ("Choose another target, or rename the member first.",),
    ),
    "reference-not-movable": Explanation(
        "Move Static Member: a use of the name is not written `Source.name` (with `Source` resolving to the source class, as through a from-import or an alias; `mod.Source.name` is refused), is before the target class is defined in the target file, might run before the source class is defined or imported, is inside an f-string or template string, is in a scope that binds the target's name, is in a class body whose metaclass may answer the target's name by its spelling (`__prepare__`), or the member is used by its bare name in the class body.",
        ("Change the use that the message names to `Source.name` first.",),
    ),
    "member-not-movable": Explanation(
        "Move Static Member: the name is private or special (starts with `__`), the member is the only statement of its class, an attribute's value is not a constant or a tuple of constants, the next statement is a string that would become the docstring, the name is one that Python looks up on files, generators, and mappings (such as `write`), or that a mapping pattern, or `isinstance` with a type that the workspace mentions, looks for (such as `get`, and `aclose` for `AsyncGenerator`), the source module may run both as the script and as an import, a static method that goes to another module has a doctest or calls a function that asks which module calls it (such as `namedtuple` or `importlib.resources.files`), or a static method uses `super`, `__class__`, `global`, a private name, or a name other than a builtin or a local (such as a global of its module, when the target is in another module, or a builtin that the target module defines, or that a star import or other code may hide with a global of either module), is in a module with other `from __future__` imports than the target's, or has an annotation, type parameter, or non-constant default.",
        ("Keep the member, or remove what the message names first.",),
    ),
    "function-defined-after-class": Explanation(
        "Convert to Instance Method: the function is defined after the class, so a method could call it before it exists.",
        ("Move the function above the class as a separate change.",),
    ),
    "class-not-closed": Explanation(
        "Convert to Instance Method: the class is not a module-level class bound once, with no base, keyword, decorator, or `__getattribute__`, and used only by calling it (`allowOpenClass` accepts other uses). Extract Object from Arguments and Make Method Static: the method's class is not closed in the same way. Move Static Member: the source or the target class is not closed in the same way, or its name is deleted, or other code, or a star import, may replace it in a file that imports it, or the class computes its `__slots__` or `__match_args__`, or a library visibly gets the class or an object of it, which includes a subclass with a base class of Python that looks the member up (`allowOpenClass` accepts that last one).",
        (
            "Choose a class without bases, decorators, or other uses than calls.",
            "After asking the user, `allowOpenClass` accepts some uses, and gives up a guarantee.",
        ),
    ),
    "method-name-taken": Explanation(
        "Convert to Instance Method: the name is a dunder name, bound in a class body, used as an attribute, or matched by a class pattern.",
        ("Rename the function first to a name that no class or attribute uses.",),
    ),
    "not-a-literal": Explanation(
        "Extract Constant: the selection is not a number, string, bytes, `True`, `False`, `None`, `...`, signed number, or tuple of these, or a dict, list, or set display of these.",
        (
            "Select one literal, or a tuple, list, set, or dict of literals; for another expression use `extract-variable`.",
        ),
    ),
    "occurrence-not-equal": Explanation(
        "Extract Constant: an additional occurrence is not a literal written the same as the selection. Extract Variable: an additional occurrence is not written the same as the selection.",
        ("Give only occurrences written exactly as the selection.",),
    ),
    "occurrence-not-supported": Explanation(
        "Extract Variable: an additional occurrence is in another file, not in the selection's statement or a later statement of its block, or somewhere the new variable would not behave the same (a nested scope, f-string, match pattern, annotation, type alias, or constant expression). With `allOccurrences`, one of the occurrences in the function is; the first one takes the place of the selection. Extract Non-capturing Lambda / IIFE with `allOccurrences`: an occurrence is where the new function's variable would not behave the same.",
        (
            "Leave out the occurrence that the message names; instead of `allOccurrences`, give the others in `additionalOccurrences`.",
        ),
    ),
    "expression-not-stable": Explanation(
        "Extract Variable with additional occurrences, or all of them: the selection is not a literal, a name that nothing can rebind, or a lambda that is called at once everywhere, and `allowFewerEvaluations` is not given; or, also with that option, the function assigns or deletes a variable that the expression reads, where that can run between the first occurrence and the last; with `allOccurrences`, also when anything there is not known to leave the objects that the expression reads alone, such as `prices.append(1)`, or a call of a parameter or of another library, for `sum(prices)`.",
        (
            "Give each occurrence a call of one function, which is evaluated with the values of that moment: `extract-iife --all --new-name NAME`.",
            "Replace one occurrence only.",
            "For attribute reads such as `item.name`, after asking the user: `allowAttributeReads` takes their word that the value stays the same.",
            "After asking the user, `allowFewerEvaluations` changes how often it is evaluated.",
        ),
    ),
    "literal-position-not-supported": Explanation(
        "Extract Constant: an occurrence is where a name would behave differently: a whole expression statement, an f-string or template string, a match pattern, an annotation, a type alias or parameter, a larger expression made only of literals, a class body, or another file.",
        (
            "Leave out the occurrence that the message names, or choose a literal inside a function.",
        ),
    ),
    "mutable-literal-may-escape": Explanation(
        "Extract Constant: a dict, list, or set display is used other than by `[key]`, `.get(...)` on a dict, or as the right operand of `in` or `not in`, so the shared object could be changed or kept.",
        (
            "Keep the display where it is, or use a tuple or frozenset as a separate change that you check.",
        ),
    ),
    "invalid-constant-name": Explanation(
        "Extract Constant: the name is not an identifier, is a keyword, is not NFKC-normalized, or starts with two underscores.",
        ("Give an identifier such as `TAX_RATE`.",),
    ),
    "constant-name-taken": Explanation(
        "Extract Constant: the name is a builtin or a submodule, is already used in the file or as an attribute of the module, or is one that unittest looks up in a module.",
        ("Give another name.",),
    ),
    "name-already-used": Explanation(
        "Extract Variable, Introduce Parameter, Split Variable, and Extract Non-capturing Lambda / IIFE with `allOccurrences`: the function, or a function or class inside it, already uses the new name. Extract Object from Arguments: the type or parameter name is taken or unusable, or `dataclass` means something else.",
        ("Give another name that the function does not use.",),
    ),
    "statement-not-supported": Explanation(
        "Introduce Parameter: the selection is not in the body of a function, or not in one of the places below. Extract Variable: the expression is not in the value of an expression statement, assignment, augmented assignment, `return`, or `raise`, the condition of an `if`, or the iterable of a `for`, of a function; or the statement does not start its line, or is a docstring. Introduce Empty Conditional: the cursor is on no statement, on an `elif` clause, on a statement that does not start its line, or on one outside a function. Extract Non-capturing Lambda / IIFE with `allOccurrences`: the selection is at module level or directly in a class body, or no statement around the occurrences starts its line.",
        (
            "Select an expression in an assignment, expression statement, `return`, `raise`, `if`, or `for` header.",
        ),
    ),
    "expression-not-extractable": Explanation(
        "Introduce Parameter: the selection is in an f-string, a pattern, or an annotation, or has a part that a caller cannot evaluate in its place, such as a comprehension, `await`, `locals()`, or a private name. Extract Variable: the selection is a starred item, a slice, or an assignment target, contains `:=`, a lambda, or a comprehension (except that the whole selection may be one lambda without default arguments), or is inside an f-string or template string or an expression that Python may compute once when it compiles, such as `(1000, 2)`.",
        (
            "Select a complete value expression without `:=`, `lambda`, or an assignment target.",
        ),
    ),
    "evaluated-conditionally": Explanation(
        "Introduce Parameter: the selection is no literal or constant, and is in a branch, a loop, or another block of the function. Extract Variable: the expression might be evaluated zero times or more than once when its statement runs (after the first operand of `and` or `or`, in a conditional expression's branch, later in a comparison chain, or in a lambda or comprehension).",
        (
            "Turn the condition into an `if` statement first, or select the whole expression.",
        ),
    ),
    "evaluation-order-changes": Explanation(
        "Introduce Parameter: the function does something else before it evaluates the selection, or is a generator or async, and one may see what the other does. Extract Variable: evaluating the expression before the rest of its statement could be observed, because something evaluated before it may run code, raise, or read what the expression changes.",
        (
            "Select a larger expression, or run `extract-variable` first on what is evaluated before it.",
        ),
    ),
    "not-a-function-call": Explanation(
        "Inline Function: the cursor is not on the name of a call of a function that is defined once by a module-level `def`, or it is on the `def` without `inlineAll`.",
        (
            "Put the cursor on the name in a call of a module-level function, or on its `def` with `inlineAll`.",
        ),
    ),
    "function-not-inlinable": Explanation(
        "Inline Function: the function is async, decorated, generic, takes `*args` or `**kwargs`, has a dunder name, may be rebound, deleted, or have its code or defaults replaced; or, with `inlineAll`, deleting its `def` could change behavior.",
        ("Keep the function.",),
    ),
    "body-not-inlinable": Explanation(
        "Inline Function: the body is not statements followed by one `return` with a value, or it creates a closure, suspends, declares a global, or sees the frame it runs in.",
        (
            "Make the body statements followed by one `return`, as a separate change that you check, or keep the function.",
        ),
    ),
    "local-may-be-unassigned": Explanation(
        "Inline Function: a local of the body might be used before it is assigned, or is deleted, so the inlined code could see a value from earlier.",
        (
            "Assign the local at the start of the function, as a separate change that you check.",
        ),
    ),
    "call-not-inlinable": Explanation(
        "Inline Function: something in the call's statement may be evaluated before the call, or the call is not in a function body, unpacks arguments, does not match the parameters, or would be mangled or become a docstring.",
        (
            "Put the call on a statement of its own inside a function, such as with `extract-variable`.",
        ),
    ),
    "default-not-copyable": Explanation(
        "Inline Function: the call uses a default that a copy could make a different object.",
        ("Pass the argument explicitly in the call.",),
    ),
    "local-name-taken": Explanation(
        "Inline Function: the caller already uses the name a parameter or local of the function would get, and the inlined code cannot share the caller's variable: its value may still be read, a nested function uses it, an argument reads or assigns it at the wrong time, or it may hold an object that would be freed earlier.",
        ("Give `newLocalNames` another name for the local.",),
    ),
    "global-resolves-differently": Explanation(
        'Inline Function: a global or builtin the body uses would find something else at the call, or code may set the builtin\'s name on one of the modules, as `mock.patch("shop.open")` does.',
        ("Keep the call, or rename the local of the caller that hides the name.",),
    ),
    "function-may-be-unbound": Explanation(
        "Inline Function: the caller may run before the function's name is bound, where the call would raise `NameError`. Reorder Parameters: a name of the function may mean something else when a call runs: a builtin while the global is unbound, what `__getattr__` of the module gives, or a submodule.",
        (
            "Move the definition of the function before the code that can call it, as a separate change.",
        ),
    ),
    "function-used-otherwise": Explanation(
        "Inline Function with `inlineAll`: the function is used other than by calling it by name in its own module, calls itself, or its module has `__all__`.",
        ("Inline one call without `inlineAll`.",),
    ),
    "invalid-local-name": Explanation(
        "Inline Function: a `newLocalNames` entry does not name a local of the function, or its new name is not a usable identifier.",
        ("Give `newLocalNames` a local of the function and a usable identifier.",),
    ),
    "assignment-in-loop": Explanation(
        "Split Variable: the assignment is in the body of a loop, so its value could reach the loop's earlier statements on the next iteration.",
        (
            "Extract the loop body into a function first (`extract-method`), or choose another assignment.",
        ),
    ),
    "variable-changed-before-next-assignment": Explanation(
        "Split Variable: after the assignment and before the next `name = value` in its block, the variable is assigned another way or deleted, or a generator expression that was created earlier may assign it with `:=`.",
        ("Choose an assignment whose value is not changed before the next one.",),
    ),
    "value-may-reach-other-uses": Explanation(
        "Split Variable: a use that would keep the old name might see the assigned value: it is after the assignment's block, unless that always ends with `return` or `raise`, or a `try` or `with` statement could catch an exception before the next assignment or the end of the block.",
        (
            "Choose another assignment, or widen the change by renaming the variable as a whole (`rename`).",
        ),
    ),
    "variable-would-stop-being-local": Explanation(
        "Split Variable: the assignment is the variable's only binding, and the variable has other uses, which would then look up a global or builtin.",
        ("Use `rename` to rename the variable as a whole.",),
    ),
    "not-renameable": Explanation(
        "Rename: the name is a builtin, comes from outside the workspace, is a module (including a name bound by plain `import m`), or is not defined; or a file imports the name from two modules in the same block.",
        (
            "Rename a symbol that the workspace defines; put the cursor on its name, not on a module or an import of outside code.",
        ),
    ),
    "attribute-not-supported": Explanation(
        "Rename: the name is an attribute of a class or object (anything reached with `obj.name`, or bound in a class body); of these, Rename supports [methods](docs/rename.md#methods) and [instance attributes](docs/rename.md#instance-attributes) whose every use is proven, unless a library visibly gets the object or `isinstance` with a protocol or an abstract class, or a mapping pattern, may look for the name.",
        (
            "Rename only locals, parameters, functions, classes, globals, methods whose every use is on a known object, and `self.name` of a closed class.",
        ),
    ),
    "invalid-identifier": Explanation(
        "Rename, Extract Variable, Split Variable, and Extract Non-capturing Lambda / IIFE with `allOccurrences`: the new name is not an identifier, is a keyword, is not NFKC-normalized, or a soft keyword that changes how the program parses; for all but Rename, also a name that starts with two underscores.",
        ("Give a plain identifier that is not a keyword.",),
    ),
    "name-in-a-stub": Explanation(
        "Rename: a stub file (`.pyi`) of the workspace has the name of the module global, of the parameter of a function of the module or of its classes, or of the attribute, and stubs are not changed.",
        (
            "Change the `.pyi` stub and the code together by hand, and say that nothing has checked it, or remove the stub first.",
        ),
    ),
    "runtime-protocol-name": Explanation(
        "Rename: the old or the new name is a dunder name (`__x__`), which Python looks up by spelling; or a name that unittest finds by its spelling, such as `setUpModule`; or, for a method, a name that Python looks up on files, generators, and mappings, such as `write`, or that `isinstance` with a protocol looks for. Convert to Instance Method, Extract Object from Arguments, Inline Function with `inlineAll`, Make Method Static, Reorder Parameters, Replace Duplicate Function, Replace Parameter with Value, Remove Unused Returned Value, and Introduce Parameter: Python, its standard library, unittest, or something that a build file configures may call the function or method by its name, such as `write` of an object that `print` gets. Move Static Member and Move to Module with `createTarget`: code of the workspace lists files or modules, and could find the new file.",
        (
            "Keep the name; Python or unittest finds it by its spelling.",
            "Choose another new name if that one is the problem.",
        ),
    ),
    "private-name": Explanation(
        "Rename: the old or the new name starts with two underscores, so Python mangles it inside classes.",
        ("Choose names without two leading underscores.",),
    ),
    "binding-would-change": Explanation(
        "Rename: after the rename a name would refer to something else (a capture, an un-shadowing, or a merge of two variables), the result would not compile, a class-body name is looked up in the class and the global scope, or the old or new name may be a builtin and the global may be unbound when it is read. Also when a class body looks the name up, and the metaclass of the class is not known to run it in a plain namespace (`__prepare__`), or the name is `_generate_next_value_`, which the body of an Enum has; when an annotation in a class reads the name and the workspace sets an attribute with the old or the new name, which the annotation would find on the class; and for a global when code gives an object another class, which may be a module.",
        ("Give another new name that nothing near the uses already has.",),
        "# Refused: rename `total` to `price`, which the function already uses.\ndef f(price):\n    total = price * 2\n    return total\n# Choose a name that the function does not use, such as `doubled`.\n",
    ),
    "not-a-module-level-import": Explanation(
        "Remove Unused Import: the cursor is not on a name bound by an import statement directly in the module, in `if TYPE_CHECKING:` directly in the module, or in a function (not in a class body), or it is `from __future__`.",
        (
            "Put the cursor on a name that an `import` statement binds directly in a module or function.",
        ),
    ),
    "import-is-used": Explanation(
        "Remove Unused Import: the name is used or may be reached through the module, or something finds it in the module by its name or kind (`setUpModule`, a subclass of `unittest.TestCase`, or an entry point), or the file is a package `__init__.py`.",
        ("Keep the import.",),
    ),
    "import-may-have-effects": Explanation(
        "Remove Unused Import: not running the import could change behavior: a module might not run, or an `ImportError` might not be raised.",
        (
            "Keep the import, or remove it by hand only when the user knows the module has no effects.",
        ),
    ),
    "import-layout-not-supported": Explanation(
        "Remove Unused Import: removing the import would make the next string a docstring, or leave a block empty.",
        ("Leave the import, or put it where removing it leaves valid code.",),
    ),
    "excluded-file-imports-workspace": Explanation(
        "Remove Unused Import: a file given with `exclude` imports a module of the workspace, so it is not a separate program.",
        ("Remove that path from `exclude`.",),
    ),
    "not-an-if-statement": Explanation(
        "Introduce Guard Clause and Consolidate Duplicate Conditional Fragments: the cursor is not on the `if` of an `if` statement. Simplify Constant Condition: the cursor is not on the header of an `if` statement or an `elif` clause. Chain Exclusive Ifs: the cursor is not on the header of an `if` statement, or is on an `elif` clause. Remove Empty Conditional: the cursor is not on the `if`, `elif`, or `else` of an `if` statement.",
        ("Put the cursor on the `if` keyword.",),
    ),
    "no-early-exit-possible": Explanation(
        "Introduce Guard Clause: no branch ends with `return`, `raise`, `break`, or `continue`, and the `if` without `else` is neither last in a function or loop body (possibly inside `with` blocks that are last there) nor followed by such a statement (which its body does not end before).",
        (
            "Leave the `if`, or add a `return` or `continue` to a branch as a separate change.",
        ),
    ),
    "not-an-else-with-an-if": Explanation(
        "Collapse Else-If: the cursor is not on the `else` of an `if` statement, or on the `if` in it, or that `else` holds something besides one `if` statement.",
        (
            "Put the cursor on the `else` keyword.",
            "Move the other statements out of the `else` first, such as with `consolidate-duplicate-conditional-fragments`.",
        ),
    ),
    "not-an-elif": Explanation(
        "Expand Else-If: the cursor is not on an `elif` keyword.",
        ("Put the cursor on the `elif` keyword.",),
    ),
    "branch-not-empty": Explanation(
        "Remove Empty Conditional: a branch of the clause at the cursor, or of one after it, holds something other than `pass`.",
        (
            "Put the cursor on a later `elif`, or on the `else`, if only the clauses from there on hold only `pass`.",
        ),
    ),
    "not-a-returned-value": Explanation(
        "Remove Unused Returned Value: the cursor is not on one of several values in a `return` of a function, or on a variable that receives one from a call of a function of the workspace.",
        ("Put the cursor on the value in `return value, other`.",),
    ),
    "returns-not-supported": Explanation(
        "Remove Unused Returned Value: a `return` does not write out the same number of values, the end of the function may be reached, the function is async or a generator, or its return annotation is not `tuple[...]` with one type for each value.",
        (
            "Make every `return` of the function write out all values, such as `return a, b`.",
        ),
    ),
    "returned-value-not-removable": Explanation(
        "Remove Unused Returned Value: the value in a `return` is an expression that may do something, or a variable that may be unassigned.",
        ("Run `extract-variable` on the value in the `return` first.",),
    ),
    "value-end-may-matter": Explanation(
        "Remove Unused Returned Value: the value is not proven to be a number, a string, or another plain value, so it may be an object that does something when it is freed, such as a `TemporaryDirectory`; it would be freed when the function returns; or the caller's variable may hold such an object already, which the assignment frees.",
        ("After asking the user, `allowEarlierRelease` removes it anyway.",),
    ),
    "returned-value-is-used": Explanation(
        "Remove Unused Returned Value: a call does not take the values apart, as `lead, result = f()` does, or the variable that receives the value is read, deleted, or declared somewhere, or is not a local variable.",
        ("Take the values apart at each call first, or keep the value.",),
    ),
    "returned-value-layout-not-supported": Explanation(
        "Remove Unused Returned Value: parentheses or a line continuation are next to the value.",
        ("Remove them first.",),
    ),
    "if-layout-not-supported": Explanation(
        "Introduce Guard Clause: code follows the colon of the header or `else`, or a block starts on its header's line. Simplify Constant Condition: a block starts on the line of its `if`, `elif`, or `else:`, or is not indented more than the statement. Split And-Condition and Join Nested Ifs: the body's indentation does not extend the header's, has a form feed, or mixes tabs and spaces in different ways; or a line that ends with a backslash comes right before an `if` or a statement of the body. Consolidate Duplicate Conditional Fragments and Move Statement into Branches: a statement that would move, or the last statement of a branch, shares a line with a header or another statement; a branch is not indented more than the `if`; or the statement cannot be re-indented, for the same reasons as a body. Collapse Else-If, Expand Else-If, and Remove Empty Conditional: a header or a line to re-indent has something other than spaces and tabs before it, or comes after a line that ends with a backslash, or the lines mix tabs and spaces in different ways.",
        ("Put each header and each block on lines of their own.",),
    ),
    "if-has-no-else": Explanation(
        "Consolidate Duplicate Conditional Fragments and Move Statement into Branches: the `if` chain has no `else`, so the statement would also run when no branch runs.",
        (
            "Add `else: pass` only if the user wants it; otherwise the statement cannot move.",
        ),
    ),
    "branches-end-differently": Explanation(
        "Consolidate Duplicate Conditional Fragments: the branches do not all end with the same statement, or names in the copies bind to different symbols.",
        (
            "Make the last statements of the branches the same first, such as with `move-statement-into-branches` or `extract-variable`.",
        ),
    ),
    "statement-not-movable": Explanation(
        "Consolidate Duplicate Conditional Fragments and Move Statement into Branches: the statement has a `global` or `nonlocal` declaration, or is an annotated assignment outside a function; for Move Statement into Branches also, a later branch declares `global` or `nonlocal` a name that the statement uses.",
        ("Choose a statement without `global`, `nonlocal`, or an annotation.",),
    ),
    "not-after-an-if": Explanation(
        "Move Statement into Branches: the innermost statement at the cursor does not come right after an `if` statement in its block.",
        ("Put the cursor on the statement right after an `if` statement.",),
    ),
    "no-branch-reaches-the-statement": Explanation(
        "Move Statement into Branches: every branch ends with `return`, `raise`, `break`, or `continue`, so the statement never runs.",
        ("Delete the unreachable statement as a separate change.",),
    ),
    "next-statement-not-if": Explanation(
        "Chain Exclusive Ifs: the next statement of the block is not an `if` statement.",
        ("Put the cursor on the first of two `if` statements that follow each other.",),
    ),
    "condition-not-supported": Explanation(
        "Chain Exclusive Ifs: a condition is not `name == literal` or `literal == name` with an int, bool, str, or `None` literal, or the conditions compare different variables. Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value: the condition is not made only of `name == literal`, `name != literal`, `name is None` (or `True`, `False`, `...`), and `name`, with `not`, `and`, and `or`, or it is in an f-string or a pattern; `allowUnprovenBoolean` also takes `name.attribute`, and `allowFewerEvaluations` lets Remove Empty Conditional take any condition.",
        (
            "Compare one local variable with int, bool, str, or `None` literals using `==`.",
        ),
    ),
    "variable-not-local": Explanation(
        "Chain Exclusive Ifs: the compared name is not a local variable or parameter of the function that contains the statements. Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value: a tested name is a global, a class attribute, or a variable of an enclosing function, or the condition is in a nested function, a lambda, or a comprehension.",
        ("Choose a local variable or a parameter.",),
    ),
    "conditions-not-exclusive": Explanation(
        "Chain Exclusive Ifs: a literal of the first statement equals one of the second, such as `1` and `True`.",
        ("Keep the statements separate; both bodies can run.",),
    ),
    "variable-may-change": Explanation(
        "Chain Exclusive Ifs: a body of the first statement binds the variable, the function deletes it anywhere, a nested function or class binds or declares it, or a generator expression assigns it with `:=`. Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value: a nested function, class, or generator expression binds or declares the variable. Replace Condition with Known Value: code that may run after the outer `if` tested the variable binds or deletes it, or, for a flag that `allowUnprovenBoolean` accepts, may assign an attribute with its name.",
        ("Keep the statements separate.",),
    ),
    "equality-not-proven": Explanation(
        "Chain Exclusive Ifs: the variable is bound other than by `name = literal`, so its `__eq__` might not be the builtin one; `allowCustomEquality` lifts it. Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value: the variable is bound other than by a literal, `not`, `is`, or `in`; the same option lifts it.",
        (
            "Keep the statements separate.",
            "After asking the user, `allowCustomEquality` gives up this guarantee.",
        ),
    ),
    "invalid-condition": Explanation(
        "Introduce Empty Conditional: the condition is not one Python expression on one line without a comment.",
        ("Give only the condition, without `if` and the colon.",),
    ),
    "truth-not-proven": Explanation(
        "Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value: `name` alone is a test of a variable that is bound other than by a literal, `not`, `is`, or `in`, such as a parameter; the truth of a list can change, and `__bool__` and `__len__` can run code; `allowUnprovenBoolean` lifts it.",
        (
            "Test something else that the program knows, such as `name is None`.",
            "After asking the user, `allowUnprovenBoolean` assumes that the variable holds `True` or `False`.",
        ),
    ),
    "variable-may-be-unbound": Explanation(
        "Introduce Empty Conditional: a variable of the condition is not certainly assigned before the statement. Remove Empty Conditional: the same, so evaluating the condition might raise. Replace Condition with Known Value: an operand that would go away might raise because its variable is not assigned.",
        ("Put the cursor on a later statement, or select fewer operands.",),
    ),
    "condition-not-known": Explanation(
        "Replace Condition with Known Value: no `if` around the selection decides the condition.",
        (
            "Select a repeat of a condition inside a branch of the `if` that tests it.",
            "To give the code such an `if`, run `introduce-empty-conditional`, and then `move-statement-into-branches`.",
        ),
    ),
    "condition-value-is-used": Explanation(
        "Replace Condition with Known Value: the selection's value is used, not only its truth, and it may be something other than `True` or `False`, such as `3` for `count`.",
        (
            "Select a condition of an `if`, `while`, or `assert`, or an operand of `not`.",
        ),
    ),
    "dropped-operand-not-supported": Explanation(
        "Replace Condition with Known Value: an operand that never runs would go away with the selection, and it assigns, yields, awaits, or has a scope of its own, or uses a variable of an enclosing function, so its presence can matter.",
        ("Select only the operand that is known.",),
    ),
    "not-an-and-condition": Explanation(
        "Split And-Condition: the cursor is not on the `if` or `elif` of an `if` statement whose condition is an `and`.",
        ("Put the cursor on `if` or `elif` whose condition is an `and`.",),
    ),
    "if-has-else": Explanation(
        "Split And-Condition: the `if` has an `else` or `elif`, which both nested ifs would need. Join Nested Ifs: either `if` has an `else` or `elif`, which would belong to the joined `if`. Chain Exclusive Ifs: one of the two statements has an `else` clause.",
        ("Keep the `if`, or remove the `else` with another refactoring first.",),
    ),
    "not-nested-ifs": Explanation(
        "Join Nested Ifs: the cursor is not on the `if` or `elif` of an `if` statement whose body is only another `if` statement.",
        ("Put the cursor on an `if` whose body is only another `if`.",),
    ),
    "not-statements-of-a-generator": Explanation(
        "Extract Generator: the selection is not whole statements of a function defined with `def`.",
        ("Select whole statements inside a `def` function.",),
    ),
    "no-yield-in-selection": Explanation(
        "Extract Generator: the selection does not yield.",
        ("Include the `yield` in the selection, or use `extract-method`.",),
    ),
    "yield-inside-try-or-with": Explanation(
        "Extract Generator: the selection is inside `try` or `with`, or a selected `yield` is surrounded by a `with`, an `except` that can catch `GeneratorExit`, or a `finally` that yields or that `break`, `continue` or `return` can leave.",
        ("Select statements outside the `try` or `with`, or the whole statement.",),
    ),
    "enclosing-variable-could-change": Explanation(
        "Extract Non-capturing Lambda / IIFE and Extract Generator: the selection uses a variable of an enclosing function, which can change while the selection runs (Extract Non-capturing Lambda / IIFE) or while the generator is suspended (Extract Generator).",
        (
            "Select code that does not use the outer variable, or include where it changes.",
        ),
    ),
    "functions-not-equivalent": Explanation(
        "Replace Duplicate Function: the two functions cannot be proven to behave the same.",
        (
            "Make the two functions the same first, apart from names, comments, and layout.",
        ),
    ),
    "duplicate-used-otherwise": Explanation(
        "Replace Duplicate Function: the duplicate is used other than by calling it in its file, or the kept name means something else at a call.",
        ("Change the other uses to direct calls first.",),
    ),
    "definition-order-matters": Explanation(
        "Replace Duplicate Function: the kept function is not defined before the duplicate with only definitions that run nothing between them.",
        ("Move the function to keep before the duplicate, as a separate change.",),
    ),
    "target-module-not-usable": Explanation(
        "Move to Module: the target is not another existing non-package module (`createTarget` creates a missing one), it or an import it would gain imports a module that uses the function, or `createTarget` cannot create it without hiding or replacing another module.",
        (
            "Choose an existing module that does not use the file, or give `createTarget`.",
        ),
    ),
    "body-depends-on-its-module": Explanation(
        'Move to Module: the body uses a global that its module defines, or something that means something else, or records the module, in the target; or a builtin whose name code may set on one of the modules, as `mock.patch("shop.open")` does.',
        ("Pass what the body uses as parameters first, or move it too.",),
    ),
    "new-import-needed": Explanation(
        "Move to Module and Move Static Member (the new `from module import Target` may be a first import of a module that runs code, which includes any `@staticmethod` decorator; no room for the import line; or the target module defines `__getattr__`, which `allowImportChanges` does not lift): a file would gain or lose an import that may be the first import of a module with effects (`allowImportChanges` allows it), or would need a relative import that means another module in the target.",
        ("Ask the user, then give `allowImportChanges`.",),
    ),
    "import-cycle": Explanation(
        "Move Static Member: the target module imports, perhaps indirectly, a file that would gain the import of it (`allowImportChanges` does not lift this).",
        ("Choose a target that does not import the files that would import it.",),
    ),
    "re-export-possible": Explanation(
        "Move Static Member: a star import of the source or target module, or of a file that would gain the import of the target, or `__all__` in either, may re-export a class by a name the tool cannot follow.",
        ("Replace the star import with explicit names first.",),
    ),
    "parameters-not-groupable": Explanation(
        "Extract Object from Arguments: the parameters are not adjacent ordinary parameters with constant defaults and plain annotations, or the function is decorated or generic, or the Python that runs the tool has no `dataclasses` (3.6 and earlier).",
        (
            "Choose adjacent ordinary parameters with constant defaults and plain annotations.",
        ),
    ),
    "body-rebinds-parameter": Explanation(
        "Extract Object from Arguments: the body assigns or deletes a grouped parameter, looks it up in a class body, or reads it in an f-string.",
        (
            "Assign to a new local in the body first, as a separate change, or group other parameters.",
        ),
    ),
    "dynamic-access-possible": Explanation(
        'Extract Method (the new name, also spelled by code in a string of another file, such as `"sys.modules[\'lib\'].name"`, or with the module in one string, or in bytes, as pickle data does), Remove Unused Import, Replace Duplicate Function, Move to Module, Extract Object from Arguments, Rename, Move to Module Level, Remove Dead Assignment, Inline Variable, Return from Each Branch, Replace Parameter with Value, Remove Unused Returned Value, Convert to Instance Method, Make Method Static, Move Static Member, Extract Constant, Extract Variable, Inline Function, Chain Exclusive Ifs, Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value: `eval`, `exec`, `compile`, `locals`, `vars`, `globals`, `from m import *`, `getattr` and its relatives with the old or the new name, frames (for a variable or parameter: anything that can give a frame, a traceback, or the cells of a closure, such as `inspect.stack`, `__traceback__`, or `inspect.getclosurevars`), `import __main__`, `dir()`, or `module.__dict__` may use the name by its spelling; for Rename and Move Static Member also a path in a string (`mock.patch("lib.describe")`, `"lib:describe"`) a format field (`"{0.describe}".format(lib)`), code in a string (doctests, `timeit`, `cProfile.run`, `exec`, `-c`, the `input` of a process), a script without a suffix that mentions the name, or a module made from a file (`module_from_spec`), and for Rename an attribute of a name that may or may not be the module, a module that is used as a value, or that other code replaces (`pkg.lib = fake`, `patch("pkg.lib")`). Unroll Loop: `range` might not be the builtin, because of a star import, a submodule named `range`, code that may set the module\'s globals, or a use of the `builtins` module or `__builtins__`. Reorder Parameters: any of these may use the function by its spelling or see the order of its parameters, a string has a call of it, or data for `pickle` names it.',
        (
            "Read the message: it names the code that may use the name by its spelling. Change that code, or choose another name.",
            "For Rename, after asking the user, the `allow...Access` options give up this guarantee.",
        ),
    ),
    "keyword-callee-unknown": Explanation(
        "Rename: the cursor is on a keyword argument whose callee cannot be determined, so the parameter it names is unknown.",
        ("Rename the parameter at its `def` instead.",),
    ),
    "parameter-keyword-use-possible": Explanation(
        'Rename: the parameter may be passed by keyword by a call that cannot be traced (a method, lambda, decorated function, or function used as a value), or by a call that uses `**` unpacking, or a library may get it as the key of a dict (`Thread(target=f, kwargs={...})`, `{"()": "lib.f", "stream": ...}`), code in a string may pass it, or a module made from a file may give the function; or such a call passes the new name, which fails now or goes to `**kwargs`; or the function, or a name that imports it, is replaced by other code, such as `mock.patch`, or can be something else too, or is imported in a class body.',
        ("Keep the parameter's name, or make the calls traceable first.",),
    ),
    "dunder-all-not-analyzable": Explanation(
        "Rename: the module's `__all__` is not a list or tuple of plain string literals changed with `=`, `+=`, `.append`, and `.extend`, or a star import reads it and other code may set or change it, so the strings that name the renamed name cannot be found.",
        ("Write `__all__` as a list of string literals in the module itself first.",),
    ),
    "string-names-symbol": Explanation(
        'Split Variable: a read to rename is in an f-string `=` field or a template string. Rename: a string or template string that the program can observe as source text names the symbol: an f-string `=` field whose text cannot be copied safely, a template string interpolation, a string annotation, or a string that `typing` takes for a type (`Optional["Order"]`), an annotation of a file with `from __future__ import annotations` that names something else where it is written than in the globals of the module, or the string that gives an object its name, also a qualified one, by which pickle finds it (`Point = namedtuple("Point", ...)`). Move Static Member, Move to Module, Replace Duplicate Function, Convert to Instance Method, and Inline Function with `inlineAll`: a string that is used as a type names the member or function that would no longer be there.',
        ("Change the string that the message names first.",),
    ),
    "not-one-whole-comment": Explanation(
        "Change Comment and Remove Comment: the range does not cover exactly one whole comment: a comment after code, or all comments on consecutive lines that start in the same column. One that Python or another tool reads, such as `# noqa`, is a comment of its own, and so are those that start with `#:`. A docstring is not a comment.",
        (
            "Select the whole comment that the message shows, and nothing else.",
            "To change or drop only some of its lines, use `change-comment` with the whole of it, and give the lines that stay in the new text.",
        ),
    ),
    "new-text-not-one-comment": Explanation(
        "Change Comment: the new text is empty, has a line that is not a comment, or would not be one whole comment in the file: it would join a comment beside it, its lines would start in different columns, or one of several lines is for a tool, such as `# noqa`.",
        (
            "Start each line with `#`, in the same column, without blank lines between them.",
            "To delete the comment, use `remove-comment`.",
        ),
    ),
    "comment-unchanged": Explanation(
        "Change Comment: the comment already has the new text.",
        ("Nothing needs to change, or the range is on another comment than you mean.",),
    ),
    "comment-read-by-language": Explanation(
        "Change Comment and Remove Comment: Python, or what starts or compiles the program, reads the old or the new comment, or another one that the edit would move into or out of its place: a `#!` line, an encoding declaration in the first two lines, script metadata (`# /// script`), or a directive for Cython, Nuitka, or Pythran.",
        (
            "Change it by hand if you mean to change how the program is read, and test it.",
        ),
    ),
    "comment-text-recorded": Explanation(
        "Change Comment and Remove Comment: the comment is in a replacement field of a t-string, or of an f-string that has `=` in a field, so the source text around it can be a part of the value.",
        ("Leave the comment, or move the expression out of the string first.",),
    ),
    "code-would-change": Explanation(
        "Change Comment and Remove Comment: Python would read other code after the edit, for example because a backslash at the end of the line before the comment would join the next line.",
        ("Remove the backslash first.",),
    ),
    "not-a-git-repository": Explanation(
        "`--commit`: the workspace is not in a git repository.",
        ("Run without `--commit`, or run `git init` if the user wants that.",),
    ),
    "uncommitted-changes": Explanation(
        "`--commit`: a file that the refactoring would edit, or another source or build file of the workspace, has uncommitted changes, is not tracked, or is deleted.",
        ("Commit or stash the changes that the message names, then retry.",),
    ),
    "binding-cannot-be-followed": Explanation(
        "Any refactoring: after the edits, a module or function would be a value that the tool does not follow, as `package` in `package.module.name` when it becomes the result of a call, or a function that is called with a keyword argument when it becomes a variable; so the tool could not check what `name`, or the keyword, refers to.",
        (
            "Keep the module or function from becoming a value, such as by importing it by its full name.",
        ),
    ),
    "internal-verification-failed": Explanation(
        "The tool's own check of its result failed. This is a bug in the tool; please report it.",
        (
            "Nothing was changed. Report it: run `riktig-py report-issue`, reduce the case, and file it with the user's approval.",
        ),
    ),
    "comment-lost": Explanation(
        "A comment in code that the edit replaces is dropped, because the new code has no place for it. The behavior is the same, but what the comment explained is gone.",
        ("Read the diff, and put the comment back where it still applies.",),
    ),
    "tool-may-read-comment": Explanation(
        "Change Comment and Remove Comment: the old or the new comment looks like one that a linter, a type checker, or another tool reads, such as `# noqa`. The program is the same, but the tool may report something else. The tool does not know every such comment.",
        ("Run the tool that reads the comment.",),
    ),
    "visible-outside-workspace": Explanation(
        "A declaration that is renamed, removed, moved, or given another signature can be used by code outside the workspace, which the tool cannot see or change, so that code may stop working.",
        (
            "Check other repositories and public users of the package; they may need the same change.",
        ),
    ),
    "boolean-assumed": Explanation(
        "Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value with `allowUnprovenBoolean`: a variable or an attribute that is a test by itself is assumed to hold `True` or `False`, and reading the attribute to run no code; where that is wrong, the program can behave differently.",
        (
            "Check that the flag only ever holds `True` or `False`, that an attribute is not a property, and that nothing sets it with `setattr` or `__dict__`.",
        ),
    ),
    "function-not-supported": Explanation(
        "Introduce Parameter: the function has `*args` or `**kwargs`, which could take the new argument, or a decorator, which may look at the parameters.",
        ("Add the parameter by hand.",),
    ),
    "expression-uses-local": Explanation(
        "Introduce Parameter: the selection reads a local variable of the function or of one around it, or a parameter that was assigned before, so a caller cannot evaluate it.",
        (
            "Select an expression that includes how the variable gets its value.",
            "Run `inline-variable` on the variable first.",
        ),
    ),
    "name-differs-at-call": Explanation(
        "Introduce Parameter: a global, an import, or a builtin that the selection reads means something else at a call, or nothing: the file does not import it, a local variable hides it, or it is not certain to have the same value there.",
        ("Import the name in the file of the call, or rename what hides it.",),
    ),
    "argument-not-repeatable": Explanation(
        "Introduce Parameter: the selection reads a parameter, so the call's argument for it would be evaluated twice, and it is not a literal or a variable that keeps its value.",
        ("Run `extract-variable` on the argument first.",),
    ),
    "not-a-method": Explanation(
        "Add Override Marker: the cursor is not on the name of a method or a class where it is defined. A function inside a method is no method, and neither is one that its class binds with `global`.",
        ("Put the cursor on the name after `def` or `class`.",),
    ),
    "already-marked": Explanation(
        "Add Override Marker: the method has the marker, or, for a class, each of its methods that overrides something has it.",
        ("There is nothing to do.",),
    ),
    "overrides-nothing": Explanation(
        "Add Override Marker: every base class is known, and none has the member; or no method of the class overrides anything. A base class that only annotates it, as in `total: int`, does not have it, and neither does one that only a type checker's declarations give it, such as `read` of `io.IOBase`.",
        (
            "Look for a misspelled name, or a base method that was renamed.",
            "If a type checker still asks for the marker, add it by hand.",
        ),
    ),
    "base-not-known": Explanation(
        "Add Override Marker: what a base class is, or whether it has the member, is not certain: it is from outside the workspace and the standard library, computed, defined more than once, or changed by a decorator, or it binds the member only under a condition. For a class, that holds for one of its methods.",
        (
            "For a class, put the cursor on each method that overrides one of a known base class instead.",
            "For a base class of an installed package, add the marker by hand; a type checker verifies it.",
        ),
    ),
    "override-not-supported": Explanation(
        "Add Override Marker: a constructor (`__init__`, `__new__`), a private name (`__name`), a property with a setter or deleter, a declaration with `@overload`, or a method that the body of its class deletes again.",
        (
            "For `@overload`, put the cursor on the implementation.",
            "For a property with a setter, no place of the marker suits every type checker: suppress the finding there.",
        ),
    ),
    "marker-not-available": Explanation(
        "Add Override Marker: the file has no marker above the class, and the tool can add no import that certainly works: the other files that import a marker don't all have the same import, or it may not work in this one; and the project accepts a Python before 3.12, which has no `typing.override`, and does not declare that it always needs `typing_extensions` 4.4 or later.",
        (
            "Add a module with a marker to the project, once, and its import to one file, as the suggestion shows. From then on, the tool adds that import to the other files where it certainly works, as long as every file that imports a marker has the same one.",
            "Where other files have an import of a marker already, the message says why the tool does not add it to this one.",
            "Or declare `typing_extensions>=4.4` in the `dependencies` of `pyproject.toml`, if the project may depend on it.",
        ),
    ),
    "marker-not-certain": Explanation(
        "Add Override Marker: the name of the marker may mean something else there, because a class or function around the method binds it, a metaclass has `__prepare__`, or the file binds `override` to something that is not certainly a marker; or an import of it is not certain to do nothing else, or would bind a name that is not new in the file.",
        ("Read the message: it says what is not certain, and where.",),
    ),
    "marker-may-be-read": Explanation(
        "Add Override Marker: the workspace spells the name of the attribute that `typing.override` sets on a method, `override` between double underscores, so code may do something else for a method that has it.",
        (
            "Look at the place that the message names. If it does not matter there, add the marker by hand.",
        ),
    ),
    "not-annotatable": Explanation(
        "Add Type Annotation and Change Type Annotation: what the cursor is on cannot get a type, or a type is given for a name that is no parameter of the function.",
        (
            "Put the cursor on a parameter of a `def`, on the name of a function in its `def`, or on the only target of an assignment.",
            "Give the types of several parameters by their names, and that of the returned value as `return`.",
        ),
    ),
    "already-annotated": Explanation(
        "Add Type Annotation: the parameter or the returned value has a type already.",
        ("Leave it out.",),
    ),
    "type-not-certain": Explanation(
        "Add Type Annotation without a type: only `-> None` is added on its own, for a function whose code certainly returns nothing. Change Type Annotation without a type.",
        ("Give the type.",),
    ),
    "type-not-supported": Explanation(
        "Add Type Annotation and Change Type Annotation: the new type is not made of names, attributes, subscripts, unions, literals and quoted types, or has a name that the module does not have, or that a function or class around it has.",
        (
            "Where only the import is missing, give it with `typeImports`, such as `from shop import Order`.",
        ),
    ),
    "annotation-may-fail": Explanation(
        "Add Type Annotation and Change Type Annotation: Python evaluates the new type when it runs the `def`, and it is not certain that this works on the project's Python version and at that point of the program. Or, since Python 3.14, it evaluates the type when something reads it, which `allowAnnotationReaders` vouches for, but only type checkers import a name in it.",
        (
            'Quote the type, as in `"Order"`.',
            "Or add `from __future__ import annotations` to the file first, and check what reads its other annotations.",
        ),
    ),
    "annotations-may-be-read": Explanation(
        "Add Type Annotation and Change Type Annotation: a decorator, a library, or code such as `typing.get_type_hints` may get the function, or the class of a variable, read its annotations, and do something else by them.",
        (
            "Look at the place that the message names: it may need the type, or ignore it.",
            "Where it ignores the type, after asking the user: `allowAnnotationReaders` takes their word for that. It does not help for what exists to use the types, such as `singledispatch`, `typing.get_type_hints` of this very function, or `@dataclass`.",
        ),
    ),
    "type-import-not-supported": Explanation(
        "Add Type Annotation and Change Type Annotation with `typeImports`: what is given is not one import statement on one line, does not say which names it binds (`import *`), changes how the file compiles (`from __future__`), is lazy, or binds a name that no given type uses.",
        (
            "Give one import statement in each string, only of names that the types use.",
        ),
    ),
    "type-import-name-taken": Explanation(
        "Add Type Annotation and Change Type Annotation with `typeImports`: the import binds a name that is not new in the file: the file uses it, a star import may bind it, it is a builtin or the name of a submodule, or another file uses it on the module.",
        (
            "If the file already has the right name, leave the import out.",
            "Otherwise import it by another name, as in `from shop import Order as ShopOrder`, and use that in the type.",
        ),
    ),
    "type-checking-not-certain": Explanation(
        "Add Type Annotation and Change Type Annotation with `typeImports`: the import goes under `if TYPE_CHECKING:`, and it is not certain that it never runs there, because code may set `typing.TYPE_CHECKING` or the file uses the name for something else; or the file does not import `TYPE_CHECKING` yet, and adding that may be seen, such as by `from module import *` or by code that gets the module as a value.",
        (
            "Look at the place that the message names. If nothing there matters, add `from typing import TYPE_CHECKING` and the `if` with the import by hand.",
        ),
    ),
    "not-annotated": Explanation(
        "Change Type Annotation: what the cursor is on, or one of the names that types are given for, has no type yet.",
        ("Use `add-type-annotation` for it.",),
    ),
    "type-not-changed": Explanation(
        "Change Type Annotation: the new type is the one that is there, apart from its layout.",
        ("Leave it out.",),
    ),
    "comment-in-the-type": Explanation(
        "Change Type Annotation: there is a comment inside the old type, which would be lost.",
        ("Move the comment out of the type first.",),
    ),
    "old-type-not-certain": Explanation(
        "Change Type Annotation: Python evaluates the old type, and it is not certain that this does nothing and does not fail; or the old type names a variable of a function or class around it, or has `:=`, `yield` or `await`, which can change that function.",
        (
            "Look at what the old type does; if the program does not need it, change the type by hand.",
        ),
    ),
    "default-value-not-immutable": Explanation(
        "Introduce Parameter with `useDefaultValue`: the selection is not an immutable literal, and Python evaluates a default value only once, when it defines the function.",
        ("Leave `useDefaultValue` out, so that every call passes the expression.",),
    ),
    "earlier-release": Explanation(
        "Remove Unused Returned Value with `allowEarlierRelease`: the value is freed when the function returns, not when the caller ends, so the program can behave differently if that does something.",
        ("Check that the value is not an object that cleans up when it is freed.",),
    ),
    "annotation-reader-assumed": Explanation(
        "Add Type Annotation and Change Type Annotation with `allowAnnotationReaders`: what the message names may read the type, and it is assumed that it does nothing else because of it; where that is wrong, the program can behave differently. Where only type checkers import a name in the type, the warning says so: what evaluates the type there fails with a `NameError`.",
        (
            "Look at each place that a warning names, and check that nothing there uses the types of the function, class or module, also not what it passes them to.",
        ),
    ),
    "attribute-reads-assumed": Explanation(
        "Extract Variable with `allowAttributeReads`: reading the attribute is assumed to give the same value at each occurrence and to have no side effects; where that is wrong, the program can behave differently.",
        (
            "Check that the attribute is no property or other descriptor that runs code, and that nothing between the occurrences assigns it, such as a method that is called there.",
        ),
    ),
    "truth-tested-again": Explanation(
        "Extract Method and Extract Variable with `allowRepeatedTruthTests`: an operand of the condition is now tested for truth twice where it decides the condition, so the program can behave differently where testing it runs code or its answer changes.",
        (
            "Check that the operand gives a plain value, such as a comparison of numbers does, and run the tests.",
        ),
    ),
    "custom-equality-assumed": Explanation(
        "Chain Exclusive Ifs with `allowCustomEquality`: the variable is assumed to compare as the builtin types do; an `__eq__` of its own could make the chain behave differently. Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value with `allowCustomEquality`: the same, for a condition that is evaluated once more, or no longer.",
        ("Check that the variable never holds an object with its own `__eq__`.",),
    ),
    "fewer-evaluations": Explanation(
        "Extract Variable with `allowFewerEvaluations`: the expression is evaluated once where it was evaluated at each occurrence, so the program can behave differently. Remove Empty Conditional with the same option: the condition is no longer evaluated.",
        (
            "Check that evaluating the expression once is what the program needs, and run the tests.",
        ),
    ),
    "import-change": Explanation(
        "Move to Module and Move Static Member with `allowImportChanges`: an import is added or dropped that can run a module's code at another time.",
        (
            "Check that running the module's code at another time is harmless, and run the tests.",
        ),
    ),
    "evaluation-order-changed": Explanation(
        "Reorder Parameters with `allowEvaluationOrderChanges`: the arguments of a call are evaluated in another order, which can change behavior.",
        ("Check that the arguments do not depend on each other, and run the tests.",),
    ),
    "comment-not-moved": Explanation(
        "Reorder Parameters: a comment may be about an argument or a parameter that is now in another place.",
        (
            "Read the comment next to the call, and update it if it is about an argument that moved.",
        ),
    ),
    "dynamic-access": Explanation(
        "Rename with an `allow...Access` option: code may use the name by its spelling, so the rename can change what the program does.",
        ("Check the places that the message names, and run the tests.",),
    ),
    "open-class": Explanation(
        "A class is used other than by calling it, and `allowOpenClass` accepted that, so the change can alter what the program does.",
        ("Check how the class is used outside its calls, and run the tests.",),
    ),
    "type-hint-trusted": Explanation(
        "Rename with `trustTypeHints`: a type hint says what an object is, and Python does not check it, so the rename can change what the program does if the hint is wrong.",
        (
            "Check the hints that the warnings name, for example with a type checker, and run the tests.",
        ),
    ),
    "string-matches-name": Explanation(
        "Rename: a string equals the old name, and strings are not changed; if the program looks the symbol up with it, the lookup fails.",
        (
            "Read the string: change it by hand, as a separate change, only if it means the renamed name.",
        ),
    ),
    "framework-may-use": Explanation(
        "Rename: pytest finds tests, hooks and fixtures by their names, so after the rename it stops or starts to find one, or looks for a fixture with another name; parameters and strings that name a fixture are not renamed. Remove Unused Import: pytest may have found what was imported.",
        (
            "Rename the parameters and strings that name the fixture, and check that pytest still collects the tests.",
        ),
    ),
    "commit-failed": Explanation(
        "`--commit`: the changes are applied, but git did not commit them, for example because a hook rejected the commit.",
        (
            "The changes stay applied: read git's output in the message, fix the cause, and commit the files.",
        ),
    ),
}

EXPLANATIONS_OF_BATCH: dict[str, Explanation] = {
    "commit-unsupported-for-batch": Explanation(
        "`batch --commit`: batch results cannot be committed yet.",
        ("Apply the batch, then commit the changes yourself.",),
    ),
    "batch-edits-overlap": Explanation(
        "Batch: the action edits text that an earlier action of the batch also edits (two renames of the same name, or one extraction inside another). A rename inside the text that another refactoring replaces is not an overlap.",
        ("Run the refused action again after applying the others.",),
    ),
    "batch-semantic-conflict": Explanation(
        "Batch: the action is fine alone, but together with earlier actions of the batch it would change what a name refers to (such as `a->c` and `b->c` in one scope), or after their edits it refuses, its location has been replaced, or it would replace different text.",
        (
            "Run the refused action after the others, or drop one of the actions that the message names.",
        ),
    ),
}

if BATCH_IS_ON:
    EXPLANATIONS.update(EXPLANATIONS_OF_BATCH)


_MARKDOWN_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")


class UnknownCodeError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(
            f"riktig-py has no refusal or warning code {code!r}. It has: {', '.join(sorted(EXPLANATIONS))}."
        )


def explain(code: str) -> dict[str, Any]:
    """The protocol's explanation of a code; raises `UnknownCodeError`."""
    explanation = EXPLANATIONS.get(code)
    if explanation is None:
        raise UnknownCodeError(code)
    result: dict[str, Any] = {
        "code": code,
        "meaning": _MARKDOWN_LINK.sub(r"\1", explanation.meaning),
        "nextSteps": list(explanation.next_steps),
    }
    if explanation.example is not None:
        result["example"] = explanation.example
    return result


def text_of_explanation(explanation: dict[str, Any]) -> str:
    lines = [explanation["code"], "", explanation["meaning"], "", "What to do:"]
    lines.extend(f"- {step}" for step in explanation["nextSteps"])
    if "example" in explanation:
        lines.extend(["", "Example:", "", explanation["example"].rstrip("\n")])
    return "\n".join(lines) + "\n"
