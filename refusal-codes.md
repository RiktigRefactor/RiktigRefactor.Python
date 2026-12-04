# Refusal codes

The Python tool defines its own refusal codes; the [specification](https://github.com/RiktigRefactor/riktigrefactor.spec) does not list any, except `internal-verification-failed`.
This file is the source of truth for them, and `src/riktigrefactor/protocol.py` defines the shared ones in code.
Codes are stable, and messages may change.
A new code is listed in the release notes.
Refactorings add their own codes to the table, each prefixed with the refactoring's name in its meaning.

| Code | Meaning |
|---|---|
| `no-symbol` | There is no symbol at the cursor. |
| `invalid-selection` | The position or range is not in the file, or the selection is not one the refactoring accepts. |
| `selection-pattern-mismatch` | The code at the location is not what `selectionPattern` describes. |
| `invalid-selection-pattern` | `selectionPattern` is not a Python regular expression, or has more than one capturing group. |
| `file-not-found` | The file is not a Python file of the workspace, or the workspace directory does not exist. |
| `file-not-parseable` | A file of the workspace does not parse. |
| `unsupported-encoding` | A file of the workspace is not UTF-8. |
| `ambiguous-module-name` | Two files of the workspace have the same module name, such as `a.py` and `src/a.py`. |
| `unsupported-scoping` | The scope analysis cannot model a construct, or disagrees with CPython's symbol table. |
| `not-implemented` | The refactoring is not implemented yet. |
| `experimental-refactoring` | The refactoring is [experimental](docs/command-line.md#experimental-refactorings), and neither `--experimental` nor `allow_experimental` of `run_batch` was given. |
| `module-may-have-another-name` | Rename, Move to module, Move static member, and Extract object from arguments: a file imports the module by a shorter name than the workspace gives it, as pytest allows when a directory above it is an import root (`tests/helpers.py` imported as `helpers`), and that import may reach the name. |
| `unsupported-position` | Extract IIFE: the selection is where a lambda or def cannot go or would change meaning: in an f-string, a match pattern, an annotation, a definition with type parameters, the slices of a subscript, or the callee of a call with keyword arguments. |
| `non-local-control-flow` | Extract IIFE: the selection contains `return`, or a `break` or `continue` that leaves it. |
| `yield-in-selection` | Extract IIFE: the selection contains `yield` or `yield from`. |
| `await-in-selection` | Extract IIFE: the selection contains `await`, `async for`, `async with`, or an async comprehension. |
| `super-or-class-cell` | Extract IIFE: the selection uses `super` in a class or `__class__`. |
| `dynamic-class-namespace` | Extract IIFE: an expression is in a class body whose namespace the analysis cannot fully see: the class has a keyword such as `metaclass=` or a base that is not a builtin or a plain class of the file, the body uses `locals`, `vars`, `eval`, `exec`, or `dir`, or the expression reads `__qualname__` or `__module__`. |
| `dynamic-scope-access` | Extract IIFE: the selection uses `locals`, `vars`, `globals`, `eval`, `exec`, or `dir`; or statements are in a function that uses them; or in a module that uses names by spelling; or the selection can call one of these, or `super`, under another name, or code in the workspace reads `f_locals`; or statements assign module variables that code they run could read by spelling. |
| `nonlocal-or-global-write` | Extract IIFE: the selection contains a `global` or `nonlocal` declaration, or assigns a module global or a variable of an enclosing function from inside a function. |
| `walrus-crosses-boundary` | Extract IIFE: an expression assigns a variable with `:=`, which the lambda would bind itself. |
| `deletes-outer-variable` | Extract IIFE: the selection deletes a variable that exists outside it. |
| `expression-is-assignment-target` | Extract IIFE: the selected expression is assigned to or deleted, so it is not a value. |
| `possibly-unbound-variable` | Extract IIFE: a variable that the selection needs, or that it assigns only on some paths and the function reads afterwards, might not be assigned, so passing it would fail earlier; or an `except ... as name` clause of the selection unbinds a variable that would be returned. |
| `writes-lost-on-exception` | Extract IIFE: the statements assign a variable the function reads afterwards, inside a `try` body, a `try` that has a finally clause, or a `with` body that could observe the assignments an exception would lose, and an exception can leave the selection after an assignment. |
| `closure-captures-variable` | Extract IIFE: a function created in the selection uses a variable that changes (assigned again, in a loop, or deleted, or bound by `except ... as`), so a copy could go stale. |
| `closure-observes-written-variable` | Extract IIFE: a function defined outside the selection uses a variable that the selection assigns and that function could run during it. |
| `variable-written-by-closure` | Extract IIFE: a nested function assigns a variable that the selection uses, so reading it before the selection runs could see an old value. |
| `declaration-escapes` | Extract IIFE: the statements define a function or class that the rest of the function uses (at module level, any); or, at module level, contain an annotated assignment, or a lazy or `from __future__` import; or only their annotation `x: int` makes `x` a local variable. |
| `statements-in-class-body` | Extract IIFE: the statements are directly in a class body, where a def would become a method; select an expression instead. |
| `docstring-in-selection` | Extract IIFE: the selection includes a docstring, which would stop being one. |
| `module-variable-visible-elsewhere` | Extract IIFE: module-level statements assign a variable that a function or another module also uses, and the statements could run code that sees it. |
| `syntax-not-supported` | Extract IIFE: the selection contains, or is inside, syntax that is not on the [allow-list](src/riktigrefactor/extract_iife_allow_list.py), such as syntax of a later version of Python. Rename: a file of the workspace has syntax that is not on the [allow-list](src/riktigrefactor/rename_allow_list.py). |
| `parameter-would-capture` | Extract IIFE: in a class body, a function or comprehension in the selection reads a global that has the name of a class variable that would become a parameter. |
| `star-import-in-selection` | Extract IIFE: the selection contains `from m import *`. |
| `not-a-nested-function` | Move to module level: the cursor is not on a function that is defined once inside another function. |
| `function-captures-variable` | Move to module level: the function uses a variable of an enclosing function, `super`, or `__class__`. |
| `definition-time-behavior` | Move to module level: a decorator, type parameter, annotation, non-constant default, or mangled private name depends on where the function is defined. Move to module: a decorator, type parameter, annotation, or non-constant default. |
| `function-used-as-value` | Move to module level: the function is used other than by calling it after its definition in the same block. Move to module: a use is not a call by a name its file defines or imports. |
| `module-name-taken` | Move to module level: the module cannot have a new global with the function's name. Move to module: the target already has or uses the name. |
| `not-a-simple-assignment` | Remove dead assignment: the cursor is not on the target of a removable `name = value` of a function's local variable. |
| `variable-is-used` | Remove dead assignment: the variable is read, deleted, or declared somewhere. |
| `value-may-have-effects` | Remove dead assignment: evaluating the value may do something or raise. |
| `not-assigned-once` | Inline Variable: the variable is not a function's local bound exactly once by a removable `name = value`. |
| `value-not-inlinable` | Inline Variable: evaluating the value at each use might differ from evaluating it once. |
| `use-not-inlinable` | Inline Variable: a use might run before the assignment, or is inside an f-string or template string. |
| `not-returned-after-if` | Return from each branch: the cursor is not on a function's local variable in `return name` right after an `if` statement, or on the last assignment of a branch of that `if`; or the `return` shares its line. |
| `branch-does-not-assign` | Return from each branch: a branch of the `if`, `elif`, and `else` chain does not end with `name = value`, or there is no `else`. |
| `variable-used-in-nested-scope` | Return from each branch: a nested function, lambda, class, or comprehension uses the variable. |
| `return-inside-try-or-with` | Return from each branch: the `if` statement is inside a `try` or `with` statement, which runs code after the return. |
| `comment-would-be-lost` | Return from each branch: the `return name` statement has a comment. Extract Constant and Extract Variable: an additional occurrence contains a comment. Inline Function with `inlineAll`: deleting the `def` would delete a docstring or a comment that inlining does not copy, or would leave a comment that was right above it. Replace duplicate function and Move to module: a comment would be deleted or left behind. |
| `not-a-parameter` | Replace parameter with value: the cursor is not on a parameter of a function defined with `def`. |
| `parameter-not-removable` | Replace parameter with value: the parameter is `*args` or `**kwargs`, has a default or an annotation, the function has `*args` or `**kwargs`, removing it would leave a lone `*` or `/` or would touch a comment or line continuation, or the body does not start on a line of its own. |
| `calls-not-traced` | Replace parameter with value: the function may be called where the tool cannot see it: it is a method, a lambda, decorated, bound more than once, used as a value, or reachable by its spelling. |
| `call-not-analyzable` | Replace parameter with value: a call uses `*` or `**` unpacking, passes arguments that do not bind to the parameters (so it raises), or has the argument in parentheses or next to a comment or line continuation. |
| `argument-values-differ` | Replace parameter with value: some call does not pass the same immutable literal (a string, bytes, number, `True`, `False`, `None`, or `...`) for the parameter, or the function is never called. |
| `not-a-for-loop` | Unroll loop: the cursor is not on the header of a `for` statement. |
| `loop-iterable-not-literal` | Unroll loop: the loop is not over the builtin `range` with int literals from -5 to 256 and a step that is not 0, or a tuple or list display of literals; or `range` might be bound in the program or looked up in a class body. |
| `loop-iteration-count` | Unroll loop: the loop runs no times or more than 10 times. |
| `loop-target-not-a-name` | Unroll loop: the loop variable is not a single name. |
| `loop-break-or-continue` | Unroll loop: a `break` or `continue` belongs to the loop. |
| `loop-body-not-supported` | Unroll loop: the loop has a `global` or `nonlocal` declaration, or an annotated assignment outside a function. |
| `loop-layout-not-supported` | Unroll loop: the loop shares a line, its header or `else:` is not alone on one line or has a comment, its body starts on the header's line, or its body's indentation does not extend the loop's. |
| `not-a-module-function` | Convert to instance method: the cursor is not on a function defined once with `def` at the top level of the file. Replace duplicate function, Move to module, and Extract object from arguments: the function is not defined exactly once by a `def` directly in the file's module (for Extract object from arguments, or in a class directly in it, and not a private method or a dunder method other than `__init__`). |
| `receiver-not-first-parameter` | Convert to instance method: the receiver is not the function's first positional parameter, or it has a default. |
| `definition-changes-in-class` | Convert to instance method: a decorator, annotation, type parameter, non-constant default, private name, `super`, or `__class__` would behave differently in the class body. |
| `call-not-convertible` | Convert to instance method: a use of the function is not a call that passes `self` of a method of one class as its first positional argument and binds its arguments without error, or the function is never called. Extract object from arguments: a use is not a call that binds to the parameters, unpacks nothing, and writes at least one grouped argument, all next to each other; or it calls the function through something other than its name, a `from` import of it, or a name bound only by an import of its module; or, for a method, a use of an attribute with its name is not `self.method(...)` in a method of its class; or, for `__init__`, the class defines `__new__` or `.__init__` is used other than as `super().__init__`. Make method static: a use of the method is not a call on `self` in the file of the class, unpacks `*` or `**`, would raise `TypeError`, passes a keyword named like the receiver, is in a scope that binds the class name, or is next to a comment or parentheses. |
| `not-an-instance-method` | Make method static: the cursor is not on a method defined once in a class at the top level of the file, or on a `self.method` call of it; or the method has a decorator, is a special method, has no first positional parameter without a default, or is bound or used by its name in the class body. |
| `receiver-name-taken` | Make method static: the new receiver name is not a plain identifier, the method already uses it, or the receiver is used inside an f-string or template string. |
| `method-uses-class-context` | Make method static: the body uses `super` or `__class__`. |
| `staticmethod-not-builtin` | Make method static and Move static member: the module or class binds `staticmethod`, or the file has a star import. |
| `not-a-static-member` | Move static member: the cursor is not on a class attribute assigned once with `=`, or a `@staticmethod` with no other decorator, in a class at the top level of the file, or on a use of one as `Class.name`; or the name is bound more than once in the class. |
| `target-not-usable` | Move static member: the target is not a class defined once at the top level of its module, is a package, is the source class, is in a module that is not in the workspace (`createTarget` creates a missing module, but not a missing class in an existing one; the refusal suggests it), is defined in this file after the source class, or its body is laid out differently from the source's. |
| `member-name-taken` | Move static member: another class body binds the name, a class pattern matches an attribute with that name, or a file that uses the member already uses the target class's name for something else. |
| `reference-not-movable` | Move static member: a use of the name is not written `Source.name` (with `Source` resolving to the source class, as through a from-import or an alias; `mod.Source.name` is refused), is before the target class is defined in the target file, is inside an f-string or template string, is in a scope that binds the target's name, or the member is used by its bare name in the class body. |
| `member-not-movable` | Move static member: the name is private or special (starts with `__`), the member is the only statement of its class, an attribute's value is not a literal, or a static method uses `super`, `__class__`, `global`, a private name, or a name other than a builtin or a local (such as a global of its module, when the target is in another module), or has an annotation, type parameter, or non-constant default. |
| `function-defined-after-class` | Convert to instance method: the function is defined after the class, so a method could call it before it exists. |
| `class-not-closed` | Convert to instance method: the class is not a module-level class bound once, with no base, keyword, decorator, or `__getattribute__`, and used only by calling it (`allowOpenClass` accepts other uses). Extract object from arguments and Make method static: the method's class is not closed in the same way. Move static member: the source or the target class is not closed in the same way. |
| `method-name-taken` | Convert to instance method: the name is a dunder name, bound in a class body, used as an attribute, or matched by a class pattern. |
| `not-a-literal` | Extract Constant: the selection is not a number, string, bytes, `True`, `False`, `None`, `...`, signed number, or tuple of these, or a dict, list, or set display of these. |
| `occurrence-not-equal` | Extract Constant: an additional occurrence is not a literal written the same as the selection. Extract Variable: an additional occurrence is not written the same as the selection. |
| `occurrence-not-supported` | Extract Variable: an additional occurrence is in another file, not in the selection's statement or a later statement of its block, or somewhere the new variable would not behave the same (a nested scope, f-string, match pattern, annotation, or constant expression). |
| `expression-not-stable` | Extract Variable with additional occurrences: the selection is not a literal or a name that nothing can rebind, and `allowFewerEvaluations` is not given or the expression reads a local that is assigned from the statement on. |
| `literal-position-not-supported` | Extract Constant: an occurrence is where a name would behave differently: a whole expression statement, an f-string or template string, a match pattern, an annotation, a type alias or parameter, a larger expression made only of literals, a class body, or another file. |
| `mutable-literal-may-escape` | Extract Constant: a dict, list, or set display is used other than by `[key]`, `.get(...)` on a dict, or as the right operand of `in` or `not in`, so the shared object could be changed or kept. |
| `invalid-constant-name` | Extract Constant: the name is not an identifier, is a keyword, is not NFKC-normalized, or starts with two underscores. |
| `constant-name-taken` | Extract Constant: the name is a builtin or a submodule, or is already used in the file or as an attribute of the module. |
| `name-already-used` | Extract Variable: the function, or a function or class inside it, already uses the new name. Extract object from arguments: the type or parameter name is taken or unusable, or `dataclass` means something else. |
| `statement-not-supported` | Extract Variable: the expression is not in the value of an expression statement, assignment, augmented assignment, `return`, or `raise`, the condition of an `if`, or the iterable of a `for`, of a function; or the statement does not start its line, or is a docstring. |
| `expression-not-extractable` | Extract Variable: the selection is a starred item, a slice, or an assignment target, contains `:=`, a lambda, or a comprehension, or is inside an f-string or template string. |
| `evaluated-conditionally` | Extract Variable: the expression might be evaluated zero times or more than once when its statement runs (after the first operand of `and` or `or`, in a conditional expression's branch, later in a comparison chain, or in a lambda or comprehension). |
| `evaluation-order-changes` | Extract Variable: evaluating the expression before the rest of its statement could be observed, because something evaluated before it may run code, raise, or read what the expression changes. |
| `not-a-function-call` | Inline Function: the cursor is not on the name of a call of a function that is defined once by a module-level `def`, or it is on the `def` without `inlineAll`. |
| `function-not-inlinable` | Inline Function: the function is async, decorated, generic, takes `*args` or `**kwargs`, has a dunder name, may be rebound, deleted, or have its code or defaults replaced; or, with `inlineAll`, deleting its `def` could change behavior. |
| `body-not-inlinable` | Inline Function: the body is not statements followed by one `return` with a value, or it creates a closure, suspends, declares a global, or sees the frame it runs in. |
| `local-may-be-unassigned` | Inline Function: a local of the body might be used before it is assigned, so the inlined code could see a value from earlier. |
| `call-not-inlinable` | Inline Function: something in the call's statement may be evaluated before the call, or the call is not in a function body, unpacks arguments, does not match the parameters, or would be mangled or become a docstring. |
| `default-not-copyable` | Inline Function: the call uses a default that a copy could make a different object. |
| `local-name-taken` | Inline Function: the caller already uses the name a parameter or local of the function would get. |
| `global-resolves-differently` | Inline Function: a global or builtin the body uses would find something else at the call. |
| `function-may-be-unbound` | Inline Function: the caller may run before the function's name is bound, where the call would raise `NameError`. |
| `function-used-otherwise` | Inline Function with `inlineAll`: the function is used other than by calling it by name in its own module, calls itself, or its module has `__all__`. |
| `invalid-local-name` | Inline Function: a `newLocalNames` entry does not name a local of the function, or its new name is not a usable identifier. |
| `not-renameable` | Rename: the name is a builtin, comes from outside the workspace, is a module (including a name bound by plain `import m`), or is not defined. |
| `attribute-not-supported` | Rename: the name is an attribute of a class or object (anything reached with `obj.name`, or bound in a class body); Rename supports names only, and [instance attributes](docs/rename.md#instance-attributes). |
| `invalid-identifier` | Rename and Extract Variable: the new name is not an identifier, is a keyword, is not NFKC-normalized, or a soft keyword that changes how the program parses; for Extract Variable, also a name that starts with two underscores. |
| `runtime-protocol-name` | Rename: the old or the new name is a dunder name (`__x__`), which Python looks up by spelling. |
| `private-name` | Rename: the old or the new name starts with two underscores, so Python mangles it inside classes. |
| `binding-would-change` | Rename: after the rename a name would refer to something else (a capture, an un-shadowing, or a merge of two variables), the result would not compile, or a class-body name is looked up in the class and the global scope. |
| `not-a-module-level-import` | Remove unused import: the cursor is not on a name bound by an import statement directly in the module, in `if TYPE_CHECKING:` directly in the module, or in a function (not in a class body), or it is `from __future__`. |
| `import-is-used` | Remove unused import: the name is used or may be reached through the module, or the file is a package `__init__.py`. |
| `import-may-have-effects` | Remove unused import: not running the import could change behavior: a module might not run, or an `ImportError` might not be raised. |
| `import-layout-not-supported` | Remove unused import: removing the import would lose a comment, make the next string a docstring, or leave a block empty. |
| `excluded-file-imports-workspace` | Remove unused import: a file given with `exclude` imports a module of the workspace, so it is not a separate program. |
| `not-an-if-statement` | Introduce guard clause: the cursor is not on the `if` of an `if` statement. |
| `no-early-exit-possible` | Introduce guard clause: no branch ends with `return`, `raise`, `break`, or `continue`, and the `if` without `else` is neither last in a function or loop body (possibly inside `with` blocks that are last there) nor followed by such a statement (which its body does not end before). |
| `if-layout-not-supported` | Introduce guard clause: code follows the colon of the header or `else`, a block starts on its header's line, or a condition that must be negated has a comment inside it. |
| `not-statements-of-a-generator` | Extract generator: the selection is not whole statements of a function defined with `def`. |
| `no-yield-in-selection` | Extract generator: the selection does not yield. |
| `yield-inside-try-or-with` | Extract generator: the selection is inside `try` or `with`, or a `with` or an `except` that can catch `GeneratorExit` surrounds a selected `yield`. |
| `enclosing-variable-could-change` | Extract IIFE and Extract generator: the selection uses a variable of an enclosing function, which can change while the selection runs (Extract IIFE) or while the generator is suspended (Extract generator). |
| `functions-not-equivalent` | Replace duplicate function: the two functions cannot be proven to behave the same. |
| `duplicate-used-otherwise` | Replace duplicate function: the duplicate is used other than by calling it in its file, or the kept name means something else at a call. |
| `definition-order-matters` | Replace duplicate function: the kept function is not defined before the duplicate with only definitions that run nothing between them. |
| `target-module-not-usable` | Move to module: the target is not another existing non-package module (`createTarget` creates a missing one), it or an import it would gain imports a module that uses the function, or `createTarget` cannot create it without hiding or replacing another module. |
| `body-depends-on-its-module` | Move to module: the body uses a global that its module defines, or something that means something else, or records the module, in the target. |
| `new-import-needed` | Move to module and Move static member (the new `from module import Target` may be a first import of a module that runs code, which includes any `@staticmethod` decorator; no room for the import line): a file would gain or lose an import that may be the first import of a module with effects (`allowImportChanges` allows it), or would need a relative import that means another module in the target. |
| `import-cycle` | Move static member: the target module imports, perhaps indirectly, a file that would gain the import of it (`allowImportChanges` does not lift this). |
| `re-export-possible` | Move static member: a star import of the source or target module, or `__all__` in either, may re-export a class by a name the tool cannot follow. |
| `parameters-not-groupable` | Extract object from arguments: the parameters are not adjacent ordinary parameters with constant defaults and plain annotations, or the function is decorated or generic. |
| `body-rebinds-parameter` | Extract object from arguments: the body assigns or deletes a grouped parameter, looks it up in a class body, or reads it in an f-string. |
| `dynamic-access-possible` | Remove unused import, Replace duplicate function, Move to module, Extract object from arguments, Rename, Move to module level, Remove dead assignment, Inline Variable, Return from each branch, Replace parameter with value, Convert to instance method, Make method static, Move static member, Extract Constant, Extract Variable, and Inline Function: `eval`, `exec`, `compile`, `locals`, `vars`, `globals`, `from m import *`, `getattr` and its relatives with the old or the new name, frames, `import __main__`, `dir()`, or `module.__dict__` may use the name by its spelling. Unroll loop: `range` might not be the builtin, because of a star import, a submodule named `range`, code that may set the module's globals, or a use of the `builtins` module or `__builtins__`. |
| `keyword-callee-unknown` | Rename: the cursor is on a keyword argument whose callee cannot be determined, so the parameter it names is unknown. |
| `parameter-keyword-use-possible` | Rename: the parameter may be passed by keyword by a call that cannot be traced (a method, lambda, decorated function, or function used as a value), or by a call that uses `**` unpacking. |
| `dunder-all-not-analyzable` | Rename: the module's `__all__` is not a list or tuple of plain string literals changed with `=`, `+=`, `.append`, and `.extend`, so the strings that name the renamed name cannot be found. |
| `string-names-symbol` | Rename: a string or template string that the program can observe as source text names the symbol: an f-string `=` field whose text cannot be copied safely, a template string interpolation, or a string annotation. |
| `batch-edits-overlap` | Batch: the action edits text that an earlier action of the batch also edits (two renames of the same name, or one extraction inside another). A rename inside the text that another refactoring replaces is not an overlap. |
| `batch-semantic-conflict` | Batch: the action is fine alone, but together with earlier actions of the batch it would change what a name refers to (such as `a→c` and `b→c` in one scope), or after their edits it refuses, its location has been replaced, or it would replace different text. |
| `internal-verification-failed` | The tool's own check of its result failed. This is a bug in the tool; please report it. |
