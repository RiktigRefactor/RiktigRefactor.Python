"""What the MCP server says about each refactoring, which is often the only documentation that an agent reads, and
which options each takes.

A new refactoring needs an entry here; tests/test_mcp.py fails without one, and checks that the options are those that
the refactoring reads.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolDescription:
    does: str
    use: str
    """When to use it."""
    location: str
    """What `location` must cover."""
    needs: str
    """The main preconditions."""
    refusals: tuple[str, ...]
    """The most common refusal codes."""
    options: tuple[str, ...] = ()
    """The names of its own options; see OPTIONS."""
    required: tuple[str, ...] = ()


def _string(description: str) -> dict[str, object]:
    return {"type": "string", "description": description}


def _boolean(description: str) -> dict[str, object]:
    return {"type": "boolean", "description": description}


def _names(description: str) -> dict[str, object]:
    return {"type": "array", "items": {"type": "string"}, "description": description}


_DYNAMIC_ACCESS = (
    ("allowDynamicAccess", "every kind of access by spelling"),
    ("allowLocalsAccess", "`locals`"),
    ("allowGlobalsAccess", "`globals`"),
    ("allowEvalAccess", "`eval`, `exec`, and `compile`"),
    ("allowFramesAccess", "frames"),
    ("allowGetattrAccess", "`getattr` and its relatives"),
    ("allowNamespaceDictAccess", "`__dict__` and `vars`"),
    ("allowStarImportAccess", "`from m import *`"),
    ("allowKwargsAccess", "`**kwargs`"),
    ("allowMatchingStringsAccess", "strings that equal the name"),
    ("allowMainImportAccess", "`import __main__`"),
    ("allowSysModulesAccess", "`sys.modules`"),
    ("allowImportModuleAccess", "`importlib.import_module`"),
)

SELECTION_PATTERN = (
    "It is important to specify accurately the thing to be refactored: serious mistakes have been made by getting "
    "this wrong. A wrong location can still succeed, preserving behavior while changing the wrong code. Line and "
    "column numbers are easy to get wrong. In `selectionPattern`, give a regex for the code you intend to change: "
    "the whole identifier or keyword for a cursor, or the whole selection for a range. Write it from what you mean "
    "to change, not by reading back what is at your line and column, or it checks nothing. To say which occurrence "
    "you mean, include the surrounding code and put a group around the target, as in `var (count) = 0;`. Prefer to "
    "leave out the line and column: with a group around the target, the tool finds it, and refuses unless the regex "
    "matches exactly one place in the file. If you do give the line and column, they point at the target, not at the "
    "surrounding code. Use only one capturing group; write any others as `(?:...)`. Escape regex characters such as "
    "`(`, `.` and `[`. If the call is refused for a mismatch, correct the line and column or leave them out; do not "
    "loosen the regex to something like `.*`."
)

# A "location" is one that the protocol gives: `file`, `selectionPattern`, and optionally `start` and `end`.
LOCATION = "location"
LOCATIONS = "locations"

OPTIONS = {
    "type": _string(
        "The type of the parameter, variable or attribute at the cursor, or, on the name of a function, of the returned value. Without it, a function that "
        "certainly returns nothing gets `-> None`."
    ),
    "types": {
        "type": "object",
        "additionalProperties": {"type": "string"},
        "description": "Instead of `type`: the types of parameters by name, and of the returned value as `return`.",
    },
    "typeImports": _names(
        "Import statements that the types need, such as `from shop import Order`, one in each string. They are written "
        "under `if TYPE_CHECKING:`, where they never run, so Python before 3.14 needs the type in quotes."
    ),
    "allowAnnotationReaders": _boolean(
        "Go on although something may read the type while the program runs, taking the user's word that nothing changes what "
        "it does because of it, with a warning at each such reader. What exists to use the types, such as `singledispatch` "
        "or `@dataclass`, is still refused. This can change behavior: ask the user first."
    ),
    "newName": _string("The new name."),
    "newText": _string(
        "The new comment, with its `#` on each line. Give all of it, also the lines that stay."
    ),
    "allowOpenClass": _boolean(
        "Proceed although a class is used other than by calling it. This gives up a guarantee: ask the user first."
    ),
    "trustTypeHints": _boolean(
        "Believe type hints about which object a method or attribute is used on. A wrong hint can change behavior: ask "
        "the user first."
    ),
    "allowImportChanges": _boolean(
        "Add or drop imports even where that may run a module's code at another time. This can change behavior: ask "
        "the user first."
    ),
    "createTarget": _boolean("Create the target module if it does not exist."),
    "target": _string("Where to move it to."),
    "receiver": _string("The parameter that becomes the receiver."),
    "receiverName": _string(
        "The name of the new receiver parameter (default: the class name in snake_case)."
    ),
    "pass": {
        "type": "string",
        "enum": ["receiver"],
        "description": "What the method gets; Python supports only the receiver.",
    },
    "widenAccessibility": _boolean(
        "Accepted as in other languages; Python has no accessibility, so it changes nothing."
    ),
    "parameters": _names("Names of parameters of the function."),
    "typeName": _string("The name of the new dataclass."),
    "parameterName": _string("The name of the parameter that takes its place."),
    "allowEvaluationOrderChanges": _boolean(
        "Also reorder arguments that may depend on each other. This can change behavior: ask the user first."
    ),
    "additionalOccurrences": LOCATIONS,
    "allOccurrences": _boolean(
        "Replace every occurrence (in the function around the selection; in the file for extract-constant), or refuse "
        "and name each that cannot be replaced. Prefer it when the expression is to have one place to change."
    ),
    "allowFewerEvaluations": _boolean(
        "Go on although an expression is then evaluated fewer times, or no longer. This can change behavior: ask the "
        "user first."
    ),
    "allowAttributeReads": _boolean(
        "Replace every occurrence of attribute reads such as `item.name`, taking the user's word that reading them gives "
        "the same value throughout and has no side effects. Where the function visibly assigns the attribute, it is still "
        "refused. This can change behavior: ask the user first."
    ),
    "allowRepeatedTruthTests": _boolean(
        "Name a condition such as `a < b and c < d` although the truth of an operand is then tested twice, which only an "
        "object with its own `__bool__` or `__len__` can notice. This can change behavior: ask the user first."
    ),
    "allowCustomEquality": _boolean(
        "Go on although the variable might hold an object with its own `__eq__`. This can change behavior: ask the "
        "user first."
    ),
    "allowUnprovenBoolean": _boolean(
        "Assume that a variable or an attribute that is a test by itself, as in `if verbose:` or `if self.verbose:`, "
        "holds True or False. This can change behavior: ask the user first."
    ),
    "useDefaultValue": _boolean(
        "Give the new parameter the literal as its default value, and leave every call as it is. For a method, or a "
        "function whose callers are not all known."
    ),
    "allowEarlierRelease": _boolean(
        "Remove a value although it may be an object that does something when it is freed, such as a "
        "`TemporaryDirectory`. This can change behavior: ask the user first."
    ),
    "condition": _string(
        'The condition to test, such as `kind == "night"`, which may test only local variables.'
    ),
    "exclude": _names(
        "Files and directories of separate programs that the import cannot affect."
    ),
    "inlineAll": _boolean("Inline every call of the function and delete its def."),
    "newLocalNames": {
        "type": "object",
        "additionalProperties": {"type": "string"},
        "description": "The name in the caller of each parameter or local of the function that should not keep its own.",
    },
    "keep": LOCATION,
    **{
        name: _boolean(
            f"Rename although {what} may use the name. This can change behavior: ask the user first."
        )
        for name, what in _DYNAMIC_ACCESS
    },
}


TOOL_DESCRIPTIONS = {
    "rename": ToolDescription(
        "Renames a local, parameter, function, class, module-level name, method, or `self.name` attribute, with all its "
        "references in every file.",
        "A name is wrong, vague, or abbreviated. Better than search and replace, which also changes other symbols.",
        "A cursor on the name.",
        "The workspace defines the symbol, and nothing may use it by its spelling.",
        (
            "binding-would-change",
            "dynamic-access-possible",
            "attribute-not-supported",
            "runtime-protocol-name",
        ),
        (
            "newName",
            "allowOpenClass",
            "trustTypeHints",
            *(name for name, _ in _DYNAMIC_ACCESS),
        ),
        ("newName",),
    ),
    "move-to-module-level": ToolDescription(
        "Moves a nested function that captures nothing to module level.",
        "A nested function does not use the function around it, and you want to test or reuse it.",
        "A cursor on the name of the nested function.",
        "It uses no variable of an enclosing function, and is only called.",
        (
            "function-captures-variable",
            "function-used-as-value",
            "module-name-taken",
        ),
    ),
    "inline-variable": ToolDescription(
        "Replaces the uses of a variable that is assigned once with its value.",
        "The name says no more than the value.",
        "A cursor on the variable.",
        "A local bound exactly once, to a value that is the same each time it is evaluated.",
        ("not-assigned-once", "value-not-inlinable", "use-not-inlinable"),
    ),
    "split-variable": ToolDescription(
        "Renames one assignment of a variable, and the reads that only it reaches.",
        "One variable holds different things one after another, such as `temp`.",
        "A cursor on the target of `name = value`.",
        "A local of a function, assigned outside loops, that no nested function uses.",
        (
            "value-may-reach-other-uses",
            "assignment-in-loop",
            "name-already-used",
        ),
        ("newName",),
        ("newName",),
    ),
    "convert-to-instance-method": ToolDescription(
        "Makes a module-level function a method of the class whose `self` every call passes.",
        "A function works mostly on one of its parameters.",
        "A cursor on the name of the function.",
        "The class is closed, and every use is a call that passes `self` as the first argument.",
        ("class-not-closed", "call-not-convertible", "receiver-not-first-parameter"),
        ("receiver", "allowOpenClass"),
        ("receiver",),
    ),
    "remove-dead-assignment": ToolDescription(
        "Deletes an assignment to a local that is never read.",
        "A value is computed into a variable and never used.",
        "A cursor on the target of the assignment.",
        "The variable is never read, and evaluating the value can do nothing.",
        ("variable-is-used", "value-may-have-effects", "not-a-simple-assignment"),
    ),
    "return-from-each-branch": ToolDescription(
        "Returns the value from each branch of an `if`, instead of assigning a variable that is returned after it.",
        "Each branch only sets the variable that is returned right after.",
        "A cursor on the name in `return name`.",
        "Every branch, with an `else`, ends with `name = value`.",
        ("branch-does-not-assign", "not-returned-after-if"),
    ),
    "replace-parameter-with-value": ToolDescription(
        "Drops a parameter that every call passes the same literal, and assigns the literal in the body.",
        "A parameter offers a choice that nobody makes.",
        "A cursor on the parameter in the `def`.",
        "Every call of the function is visible and passes the same immutable literal.",
        ("calls-not-traced", "argument-values-differ", "call-not-analyzable"),
    ),
    "introduce-parameter": ToolDescription(
        "Turns an expression in a function into a parameter, and passes the expression at every call.",
        "A function has a value built in that its callers should choose, or that a test wants to replace.",
        "A range: a whole expression in the body of the function.",
        "Every call is found, and the expression is a literal or a constant, or the function evaluates it once and "
        "before anything else.",
        ("evaluation-order-changes", "calls-not-traced", "name-differs-at-call"),
        ("newName", "useDefaultValue"),
        ("newName",),
    ),
    "remove-unused-returned-value": ToolDescription(
        "Takes a value that no caller reads out of every `return` of a function, and out of every call.",
        "A function returns several values, as after `extract_method`, and nobody uses one of them.",
        "A cursor on the value in a `return a, b`, or on the variable that receives it, as in `a, b = f()`.",
        "Every call is found and takes the values apart, no caller reads that variable, and the value is a literal or a "
        "variable that holds plain values.",
        ("returned-value-is-used", "value-end-may-matter", "calls-not-traced"),
        ("allowEarlierRelease",),
    ),
    "reorder-parameters": ToolDescription(
        "Puts the parameters of a function in another order and updates every call.",
        "The order surprises callers, or must change before another step.",
        "A cursor on the name of the function.",
        "Every call is visible, and the arguments can be evaluated in the new order. Give all the parameters.",
        ("calls-not-traced", "evaluation-order", "dynamic-access-possible"),
        ("parameters", "allowEvaluationOrderChanges"),
        ("parameters",),
    ),
    "add-override-marker": ToolDescription(
        "Puts `@override` directly above the `def` of a method that certainly overrides one of a base class, or above each such "
        "method of a class, with the import of the marker, and proves that the program runs the same.",
        "A type checker reports a missing marker, as mypy does with `explicit-override`, or a renamed base method should "
        "not leave its overrides behind.",
        "A cursor on the name of a method, or of a class for all its methods, where it is defined.",
        "The base class is in the workspace or the standard library and has the member. The file has a marker, the other "
        "files of the project all import the same one, every Python that the project accepts has `typing.override`, or the "
        "project declares `typing_extensions>=4.4`; otherwise the refusal `marker-not-available` shows what to add by hand, "
        "once in a project.",
        ("marker-not-available", "base-not-known", "overrides-nothing"),
    ),
    "add-type-annotation": ToolDescription(
        "Adds the types that you give to the parameters and the returned value of a function, or to a variable or an attribute, and proves "
        "that the program runs the same. It does not check that a type is right: run a type "
        "checker afterwards.",
        "A type checker reports a missing type, or a reader has to guess it.",
        "A cursor on the name of a function, for its returned value or, with `types`, for several types at once; or on a "
        "parameter.",
        "Nothing that visibly gets the function can read its annotations at run time, and a type that Python evaluates is "
        "certain to work. Code that finds the function by a computed name is not looked for.",
        ("annotations-may-be-read", "annotation-may-fail", "type-not-certain"),
        ("type", "types", "typeImports", "allowAnnotationReaders"),
    ),
    "change-type-annotation": ToolDescription(
        "Gives a parameter, a returned value, a variable or an attribute that has a type another one, and proves that the "
        "program runs the same. It does not check that the new type is right: run a type checker afterwards.",
        "A type is too wide, such as `Any`, or says too little, such as `dict`.",
        "A cursor on the name of a function, for its returned value or, with `types`, for several types at once; on a "
        "parameter; or on a variable or attribute in the statement that has its type.",
        "Nothing that visibly gets the function can read its annotations at run time, the new type is certain to work "
        "where Python evaluates it, and nothing misses the old one. Code that finds the function by a computed name is "
        "not looked for.",
        ("annotations-may-be-read", "old-type-not-certain", "not-annotated"),
        ("type", "types", "typeImports", "allowAnnotationReaders"),
    ),
    "unroll-loop": ToolDescription(
        "Replaces a small `for` loop with a copy of its body for each value.",
        "A loop treats some of its few values differently.",
        "A cursor on `for`.",
        "The loop is over literals or `range` of literals, at most 10 times, without `break` or `continue`.",
        ("loop-iterable-not-literal", "loop-iteration-count"),
    ),
    "simplify-constant-condition": ToolDescription(
        "Replaces an `if` or `elif` whose condition literals decide with the branch that runs, or takes the literals out of "
        "a condition that they do not decide, as in `True and a`.",
        "A condition is constant, often after another refactoring wrote a value in place of a name.",
        "A cursor on `if` or `elif`.",
        "The condition is made only of literals, or has one as an operand of `and` or `or`, and the dead code changes "
        "nothing by being there.",
        ("condition-not-constant", "dropped-code-changes-scopes"),
    ),
    "remove-unused-import": ToolDescription(
        "Deletes an import of a name that nothing uses, when not running it cannot be observed.",
        "An import is left over.",
        "A cursor on the imported name.",
        "Nothing uses the name, and importing the module has no effects.",
        ("import-is-used", "import-may-have-effects"),
        ("exclude",),
    ),
    "introduce-guard-clause": ToolDescription(
        "Un-nests an `if` by leaving early with `return`, `continue`, or the jump that follows.",
        "The main path of a function is nested in an `if`.",
        "A cursor on `if`.",
        "A branch can leave early without changing what runs.",
        ("no-early-exit-possible", "if-layout-not-supported"),
    ),
    "split-and-condition": ToolDescription(
        "Turns `if a and b:` without `else` into two nested `if`s.",
        "One part of the condition needs code or a comment of its own.",
        "A cursor on `if` or `elif`.",
        "The condition is an `and`, and there is no `else`.",
        ("not-an-and-condition", "if-has-else"),
    ),
    "join-nested-ifs": ToolDescription(
        "Turns `if a:` whose body is only `if b:` into `if a and b:`.",
        "An `if` holds only another `if`.",
        "A cursor on the outer `if` or `elif`.",
        "Neither `if` has an `else`.",
        ("not-nested-ifs", "if-has-else"),
    ),
    "consolidate-duplicate-conditional-fragments": ToolDescription(
        "Moves the statement that every branch of an `if` ends with to after the `if`.",
        "Every branch ends with the same statement.",
        "A cursor on `if`.",
        "The `if` has an `else`, and the statements are the same with the same meaning.",
        ("branches-end-differently", "if-has-no-else"),
    ),
    "move-statement-into-branches": ToolDescription(
        "Moves the statement after an `if` to the end of each of its branches.",
        "The statement is to differ between the branches.",
        "A cursor on the statement after the `if`.",
        "The `if` has an `else`.",
        ("if-has-no-else", "not-after-an-if"),
    ),
    "chain-exclusive-ifs": ToolDescription(
        "Joins an `if` with the next one into an `if`/`elif` chain.",
        "Ifs in a row compare one variable with different values.",
        "A cursor on the first `if`.",
        "Each condition is `name == literal` with a different literal, and no body changes the variable.",
        ("condition-not-supported", "equality-not-proven", "variable-may-change"),
        ("allowCustomEquality",),
    ),
    "collapse-else-if": ToolDescription(
        "Turns an `else:` that holds only an `if` into an `elif`.",
        "Cases are nested in each other that could be one chain.",
        "A cursor on `else`, or on the `if` in it.",
        "The `if` is the only statement of the `else`.",
        ("not-an-else-with-an-if",),
    ),
    "expand-else-if": ToolDescription(
        "Turns an `elif` into an `else:` that holds an `if`.",
        "A statement is to go before one of the later cases of a chain.",
        "A cursor on `elif`.",
        "Each clause starts its line.",
        ("not-an-elif",),
    ),
    "remove-empty-conditional": ToolDescription(
        "Deletes an `if` whose branches hold only `pass`, or the clauses at its end that do.",
        "Simplifying left a case with nothing to do, or an `else: pass`.",
        "A cursor on `if` for the whole statement, or on the `elif` or `else` from which on all is to go.",
        "Evaluating the conditions that go away does nothing: they test only local variables, as for "
        "`introduce_empty_conditional`.",
        ("branch-not-empty", "condition-not-supported", "equality-not-proven"),
        ("allowCustomEquality", "allowUnprovenBoolean", "allowFewerEvaluations"),
    ),
    "introduce-empty-conditional": ToolDescription(
        "Puts `if condition: pass` with `else: pass` before a statement.",
        "First step of lifting a condition that nested code repeats: then move the statements after it into both "
        "branches, and simplify each.",
        "A cursor on the statement.",
        "The condition is made of `name == literal`, `name is None`, and `name`, with `not`, `and`, and `or`, on "
        "local variables that are certainly assigned.",
        ("condition-not-supported", "equality-not-proven", "variable-may-be-unbound"),
        ("condition", "allowCustomEquality", "allowUnprovenBoolean"),
        ("condition",),
    ),
    "replace-condition-with-known-value": ToolDescription(
        "Replaces a condition with `True` or `False` in a branch where an `if` around it already decided it.",
        "A branch tests again what the `if` around it tested; simplify the constant condition next.",
        "The whole condition, or one operand of its `and`, `or`, or `not`.",
        "It tests local variables that nothing changes after the outer `if` tested them.",
        ("condition-not-known", "equality-not-proven", "variable-may-change"),
        ("allowCustomEquality", "allowUnprovenBoolean"),
    ),
    "replace-duplicate-function": ToolDescription(
        "Makes the calls of a duplicate function call an identical function to keep, and deletes the duplicate.",
        "Two functions are the same but for names, comments, and layout.",
        "A cursor on the duplicate; `options.keep` locates the function to keep.",
        "The functions are identical, both of one file, and the duplicate is only called.",
        ("functions-not-equivalent", "duplicate-used-otherwise"),
        ("keep",),
        ("keep",),
    ),
    "move-to-module": ToolDescription(
        "Moves a module-level function to another module, with the imports that it uses.",
        "A function belongs with the code of another module.",
        "A cursor on the name of the function.",
        "Its body means the same there, and every use is a call by a name that can be imported. `target` is the "
        "dotted name of a module.",
        ("new-import-needed", "body-depends-on-its-module", "target-module-not-usable"),
        ("target", "createTarget", "allowImportChanges"),
        ("target",),
    ),
    "extract-object-from-arguments": ToolDescription(
        "Groups parameters of a function into a new frozen dataclass and updates the calls.",
        "The same parameters travel together.",
        "A cursor on the name of the function.",
        "`parameters` are adjacent plain parameters, and every call is visible.",
        ("parameters-not-groupable", "call-not-convertible"),
        ("parameters", "typeName", "parameterName"),
        ("parameters", "typeName"),
    ),
    "inline-function": ToolDescription(
        "Replaces a call of a module-level function with its body.",
        "The body says as much as the name, or one call needs its own version of the code.",
        "A cursor on the name in a call, or on the `def` with `inlineAll`.",
        "The function is plain, ends with one `return`, and the call can take its statements.",
        ("call-not-inlinable", "body-not-inlinable", "local-name-taken"),
        ("inlineAll", "newLocalNames"),
    ),
    "extract-iife": ToolDescription(
        "Extract Non-capturing Lambda / IIFE: wraps an expression or whole statements in a function that captures "
        "nothing and is called at once.",
        "To see what a block reads and writes before deciding where it belongs; or, with `allOccurrences` and "
        "`newName`, to give an expression that is written several times one place to change: a local function that each "
        "occurrence calls, also where a value changes in between.",
        "A range: a whole expression, or whole statements.",
        "Control flow stays inside the selection, and what it reads and writes can be passed and returned.",
        (
            "possibly-unbound-variable",
            "non-local-control-flow",
            "writes-lost-on-exception",
            "dynamic-scope-access",
        ),
        ("newName", "allOccurrences"),
    ),
    "extract-method": ToolDescription(
        "Moves an expression or whole statements of a function into a new module-level function and calls it.",
        "A part of a function does one thing that you can name.",
        "A range inside a function: a whole expression, or whole statements.",
        "Control flow stays inside the selection, and the new name is not used in the module.",
        (
            "function-name-taken",
            "possibly-unbound-variable",
            "non-local-control-flow",
            "writes-lost-on-exception",
        ),
        ("newName", "allowRepeatedTruthTests"),
        ("newName",),
    ),
    "extract-generator": ToolDescription(
        "Moves statements that yield into a nested generator, called with `yield from`.",
        "A part of a long generator does one thing.",
        "A range of whole statements.",
        "The statements yield, and are not inside `try` or `with`.",
        ("yield-inside-try-or-with", "not-statements-of-a-generator"),
    ),
    "extract-constant": ToolDescription(
        "Moves a literal to a new module-level constant and uses its name.",
        "A literal has a meaning that its value does not tell.",
        "A range: the literal.",
        "A literal where a name behaves the same; give `allOccurrences` if it is the same fact everywhere in the file, or "
        "`additionalOccurrences` for some.",
        (
            "literal-position-not-supported",
            "constant-name-taken",
            "mutable-literal-may-escape",
        ),
        ("newName", "additionalOccurrences", "allOccurrences"),
        ("newName",),
    ),
    "extract-variable": ToolDescription(
        "Assigns an expression to a new local just before its statement and uses the local.",
        "An expression takes thought to read.",
        "A range: a whole expression.",
        "Evaluating the expression first cannot be observed.",
        ("evaluation-order-changes", "evaluated-conditionally", "name-already-used"),
        (
            "newName",
            "additionalOccurrences",
            "allOccurrences",
            "allowAttributeReads",
            "allowFewerEvaluations",
            "allowRepeatedTruthTests",
        ),
        ("newName",),
    ),
    "change-comment": ToolDescription(
        "Replaces a comment with another one, and proves that the program stays the same. It makes no claim that the new "
        "text is true.",
        "A comment is wrong, or says less than it could.",
        "A range: exactly one whole comment, which is a comment after code, or all comments on consecutive lines that "
        "start in the same column. One that a tool reads, such as `# noqa`, is a comment of its own.",
        "Neither comment is one that Python reads, such as an encoding declaration.",
        (
            "not-one-whole-comment",
            "new-text-not-one-comment",
            "comment-read-by-language",
        ),
        ("newText",),
        ("newText",),
    ),
    "remove-comment": ToolDescription(
        "Deletes a comment, with the whitespace that it would leave behind, and proves that the program stays the same.",
        "A comment only says what the code says.",
        "A range: exactly one whole comment, as for `change_comment`.",
        "The comment is not one that Python reads, such as a `#!` line.",
        ("not-one-whole-comment", "comment-read-by-language", "code-would-change"),
    ),
    "make-method-static": ToolDescription(
        "Makes a method of a closed class a `@staticmethod` that takes its receiver as a parameter.",
        "A method is to move elsewhere, or is hard to test.",
        "A cursor on the name of the method.",
        "The class is closed, and every use of the method is a call on `self` in its file.",
        ("class-not-closed", "call-not-convertible", "method-uses-class-context"),
        ("receiverName", "pass"),
    ),
    "move-static-member": ToolDescription(
        "Moves a `@staticmethod` or constant class attribute to another closed class and updates its uses.",
        "A function or constant is used more by another class than by its own.",
        "A cursor on the member name, or on a `Source.name` use.",
        "Both classes are closed; `target` is `CLASS` or `module.CLASS`.",
        ("class-not-closed", "new-import-needed", "reference-not-movable"),
        (
            "target",
            "createTarget",
            "allowImportChanges",
            "allowOpenClass",
            "widenAccessibility",
        ),
        ("target",),
    ),
}
