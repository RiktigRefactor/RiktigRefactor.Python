"""Extract Method: moves a selection into a new module-level function, and calls it where the selection was.

It is Extract Non-capturing Lambda / IIFE with a name and a new home (the specification's refactorings/extract-method.md,
Python section): the selection, its preconditions, and its data flow are those of riktigrefactor.extract_iife. Only the
place of the function changes, so this module adds what the name and the new place need; see docs/extract-method.md.
"""

from __future__ import annotations

import argparse
import ast
import copy
import keyword
import re
import unicodedata
from collections.abc import Iterator

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.dynamic_access import (
    find_dynamic_access,
    find_uses_of_the_spelling_outside_the_binding_model,
)
from riktigrefactor.extract_iife import Codes, Extraction, Plan
from riktigrefactor.module_import_effects import (
    imports_that_may_reach_by_another_module_name,
    names_of_submodules,
    names_the_file_may_be_imported_as,
)
from riktigrefactor.moved_code import moved_code_changed
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.names_in_build_files import build_file_mentioning, module_spelling
from riktigrefactor.names_in_strings import (
    doctests_naming,
    find_strings_naming_globals,
)
from riktigrefactor.names_of_test_frameworks import role_of_a_module_global
from riktigrefactor.names_set_from_outside import (
    may_be_a_builtin,
    star_import_that_may_bind,
    why_global_may_be_set_from_outside,
    why_unspelled_global_may_be_set,
)
from riktigrefactor.parentheses import has_line_break, is_the_same_without_parentheses
from riktigrefactor.protocol import (
    ALLOW_REPEATED_TRUTH_TESTS_OPTION,
    DynamicAccess,
    ExtractMethodRequest,
    Location,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    returning_refusals,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    add_option_for_repeated_truth_tests,
    required_name,
)
from riktigrefactor.reindentation import reindented_expression
from riktigrefactor.rename import workspace_imports_main
from riktigrefactor.repeated_truth_tests import (
    SUGGESTION_TO_ALLOW_REPEATED_TRUTH_TESTS,
)
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    Scope,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.soft_keywords import SOFT_KEYWORDS
from riktigrefactor.source_statements import (
    continues_the_line_before,
    is_fully_parenthesized,
    lines_with_endings,
    newline_of,
    start_including_comments_above,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.spelled_names import is_spelled_nowhere
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class ExtractMethodCodes:
    """The refusal codes of Extract Method, besides those of Extract Non-capturing Lambda / IIFE (see refusal-codes.md)."""

    NO_ENCLOSING_FUNCTION = "no-enclosing-function"
    INVALID_FUNCTION_NAME = "invalid-function-name"
    FUNCTION_NAME_TAKEN = "function-name-taken"
    FUNCTION_NAME_HAS_A_ROLE = "function-name-has-a-role"
    PRIVATE_NAME_IN_CLASS = "private-name-in-class"
    STAR_IMPORT_MAY_BIND_FUNCTION_NAME = "star-import-may-bind-function-name"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"
    STRING_WOULD_BECOME_DOCSTRING = "string-would-become-docstring"


_INDENT_UNIT = "    "
_FUNCTION_SCOPES = (ScopeKind.FUNCTION, ScopeKind.LAMBDA)
_LINES_OF_ENCODING_DECLARATION = 2
_ENCODING_DECLARATION = re.compile(r"[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+")


def _check_function_name(name: object) -> None:
    def invalid(why: str) -> RefusalError:
        return RefusalError(
            ExtractMethodCodes.INVALID_FUNCTION_NAME,
            f"{name!r} {why}.",
            suggestion="Choose another name.",
        )

    if not isinstance(name, str) or not name.isidentifier():
        raise invalid("is not a valid identifier")
    if keyword.iskeyword(name) or name in SOFT_KEYWORDS:
        raise invalid("is a keyword")
    if unicodedata.normalize("NFKC", name) != name:
        raise invalid(
            "is not NFKC-normalized, so Python would read it as a different name"
        )
    if name.startswith("__") and name.endswith("__"):
        raise RefusalError(
            ExtractMethodCodes.FUNCTION_NAME_HAS_A_ROLE,
            f"{name} is a dunder name, which Python looks up by its spelling.",
            suggestion="Choose another name.",
        )


def _is_private_name(name: str) -> bool:
    """A name that Python mangles inside a class body."""
    return name.startswith("__") and not name.endswith("__")


def _may_mean(identifier: str, name: str) -> bool:
    """Whether the identifier is the name, or a private name that some class mangles to it (`__x` to `_Class__x`).

    Python reads an identifier in its NFKC form, so `helper` spelled with a fullwidth `h` (U+FF48) is `helper`.
    """
    identifier = unicodedata.normalize("NFKC", identifier)
    return identifier == name or (
        _is_private_name(identifier)
        and name.startswith("_")
        and name.endswith(identifier)
        and len(name) > len(identifier) + 1
    )


def _identifiers_in(root: ast.AST) -> Iterator[tuple[str, ast.AST]]:
    """Every identifier that the syntax under the root spells, with the node that holds it: not the text of strings."""
    for node in ast.walk(root):
        if isinstance(node, ast.Constant):
            continue
        for field_name, value in ast.iter_fields(node):
            values = value if isinstance(value, list) else [value]
            for item in values:
                if isinstance(item, str):
                    for part in item.split("."):
                        yield part, node


def _names_spelled_in_code(text: str) -> set[str]:
    """The names that the text spells when it is read as a Python expression: as a variable, an attribute, a keyword, or
    a string inside it, as `sys.modules["prices"].tax` and `getattr(prices, "tax")` do; none when it is not one.
    """
    if not re.search(r"[^\W\d]", text) or len(text) > 2000:
        return set()
    try:
        tree = syntax_trees.parse(text.strip(), mode="eval")
    except (SyntaxError, ValueError):
        return set()
    spelled = {identifier for identifier, _ in _identifiers_in(tree)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            spelled.update(node.value.split("."))
    return spelled


class _MethodExtraction(Extraction):
    ACCEPTS_BODIES_OF_GENERIC_DEFINITIONS = True
    SUGGESTION_FOR_REPEATED_TRUTH_TESTS = SUGGESTION_TO_ALLOW_REPEATED_TRUTH_TESTS

    def __init__(self, request: ExtractMethodRequest, workspace: Workspace) -> None:
        _check_function_name(request.new_name)
        super().__init__(request, workspace)
        self.new_name = request.new_name
        self.function_symbol = Symbol(
            SymbolKind.BINDING, self.file.module_key, (), self.new_name
        )

    # ---- preconditions that the name and the new place add ----

    def check_kind_of_scope(self) -> None:
        scope: Scope | None = self.scope
        while scope is not None and scope.kind is ScopeKind.COMPREHENSION:
            scope = scope.parent
        if scope is None or scope.kind not in _FUNCTION_SCOPES:
            raise self.refuse(
                ExtractMethodCodes.NO_ENCLOSING_FUNCTION,
                "The selection is not in a function: at module level or in a class body, its variables are attributes "
                "of the module or the class, which a function of the module would not assign.",
            )
        self.check_no_private_names()
        self.check_name_is_free()

    def plan(self) -> Plan:
        plan = super().plan()
        self.check_builtins_are_those_of_the_enclosing_function()
        return plan

    def check_builtins_are_those_of_the_enclosing_function(self) -> None:
        """A function keeps the builtins that its module has when its `def` runs, and the new one's runs at another time
        than that of the function around the selection. Only a workspace that spells `__builtins__` nowhere is known
        not to replace them.
        """
        if not is_spelled_nowhere(self.workspace, "__builtins__"):
            raise self.refuse(
                Codes.DYNAMIC_SCOPE_ACCESS,
                "The workspace spells __builtins__, so a module may replace its builtins; the new function is defined at "
                "another time than the code that it holds, and could get other ones.",
            )

    def check_no_string_becomes_the_docstring(self) -> None:
        if not self.is_statements:
            return
        first = self.selection.statements[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            raise self.refuse(
                ExtractMethodCodes.STRING_WOULD_BECOME_DOCSTRING,
                "The selection starts with a string that is a statement, which would become the docstring of the "
                "new function.",
            )

    def is_in_a_class(self) -> bool:
        node = self.parents.get(id(self.selection.anchor))
        while node is not None:
            if isinstance(node, ast.ClassDef):
                return True
            node = self.parents.get(id(node))
        return False

    def check_no_private_names(self) -> None:
        """A class body mangles `__name`; code at module level is not in one."""
        if not self.is_in_a_class():
            return
        if _is_private_name(self.new_name):
            raise self.refuse(
                ExtractMethodCodes.PRIVATE_NAME_IN_CLASS,
                f"The call of {self.new_name} would be in a class, which mangles a name that starts with two "
                "underscores; the function at module level would keep its name.",
            )
        for root in self.selected_roots():
            for identifier, node in _identifiers_in(root):
                if _is_private_name(identifier):
                    location = (
                        self.file.location_of_node(node)
                        if hasattr(node, "lineno")
                        else None
                    )
                    raise RefusalError(
                        ExtractMethodCodes.PRIVATE_NAME_IN_CLASS,
                        f"{identifier} is a private name, which Python mangles only inside the class.",
                        location,
                    )

    def check_name_is_free(self) -> None:
        """Adding the function must not change what any name means, and the call must reach it (H-1, H-4, H-5, H-6)."""
        name, file, context = self.new_name, self.file, self.context

        def taken(why: str, location: Location | None = None) -> RefusalError:
            return RefusalError(
                ExtractMethodCodes.FUNCTION_NAME_TAKEN,
                f"{name} cannot be a new name of the module {file.module_key}: {why}.",
                location,
                "Choose another name.",
            )

        def has_a_role(why: str, location: Location | None = None) -> RefusalError:
            return RefusalError(
                ExtractMethodCodes.FUNCTION_NAME_HAS_A_ROLE,
                f"{name} cannot be the name of the new function: {why}.",
                location,
                "Choose another name.",
            )

        if may_be_a_builtin(context, name):
            raise taken("it is a builtin, or code may add it to builtins")
        for identifier, node in _identifiers_in(file.tree):
            if _may_mean(identifier, name):
                location = (
                    file.location_of_node(node) if hasattr(node, "lineno") else None
                )
                raise taken("the file already uses the name", location)
        for occurrence in context.bindings.occurrences:
            if not _may_mean(occurrence.source_name, name):
                continue
            for symbol in (occurrence.symbol, *occurrence.alternatives):
                if symbol.module == file.module_key and not symbol.scope:
                    raise taken(
                        f"{occurrence.file} reads it from the module",
                        context.file(occurrence.file).location_of_offsets(
                            occurrence.start_offset, occurrence.end_offset
                        ),
                    )
        if (
            name in names_of_submodules(self.workspace, file)
            or f"{file.module_key}.{name}" in self.workspace.modules
        ):
            raise taken(
                "it is, or may be, the name of a submodule, whose import binds the same name"
            )
        self.check_no_star_import_involves_the_name()
        role = role_of_a_module_global(name)
        if role is not None:
            raise has_a_role(role)
        build_file = build_file_mentioning(
            self.workspace.build_files, name, module_spelling(file)
        )
        if build_file is not None:
            raise has_a_role(
                f"{build_file.path} mentions the name and the module, so it may name it",
                build_file.location_of(name),
            )
        if is_spelled_nowhere(self.workspace, name):
            set_from_outside = why_unspelled_global_may_be_set(context, file, name)
            if set_from_outside is not None:
                raise taken(*set_from_outside)
            return
        for other, statement in imports_that_may_reach_by_another_module_name(
            self.workspace, file, name
        ):
            raise RefusalError(
                RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                f"This import may reach {name} of {file.path} by another module name.",
                other.location_of_node(statement),
            )
        if workspace_imports_main(context):
            raise self.dynamic_access(
                "the import of __main__, which can be this module,", None
            )
        for access, description, location in find_dynamic_access(
            context, [self.function_symbol]
        ):
            if access is not DynamicAccess.STAR_IMPORT:
                raise self.dynamic_access(description, location)
        for found in find_strings_naming_globals(context, [self.function_symbol]):
            raise self.dynamic_access(found.description, found.location)
        for other, node in _strings_spelling_the_module_and_the_name(
            self.workspace, file, name
        ):
            raise self.dynamic_access(
                f"the string {node.value!r} in {other.path}, which spells the module and the name, as the data "
                "that pickle loads does,",
                other.location_of_node(node),
            )
        if next(
            find_uses_of_the_spelling_outside_the_binding_model(context, name), None
        ):
            for other, node in _strings_naming_the_module(self.workspace, file):
                raise self.dynamic_access(
                    f"the string {node.value!r} in {other.path}, with which a library such as typing.ForwardRef "
                    "can import the module and read a name that a string spells,",
                    other.location_of_node(node),
                )
        for found in doctests_naming(context, {name}):
            raise self.dynamic_access(
                f"{found.description}, which the tool does not analyze,",
                found.location,
            )
        set_from_outside = why_global_may_be_set_from_outside(context, file, name)
        if set_from_outside is not None:
            raise taken(*set_from_outside)
        for other in self.workspace.files.values():
            for node in ast.walk(other.tree):
                if (
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, bytes)
                    and name in words_in_text(node.value.decode("latin-1"))
                ):
                    raise self.dynamic_access(
                        f"bytes in {other.path} that spell the name, which may be data that names a global, as a "
                        "pickle does,",
                        other.location_of_node(node),
                    )
                if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                    continue
                if name not in _names_spelled_in_code(node.value):
                    continue
                if other is file:
                    raise taken(
                        "a string of the file reads as code that spells the name, and Python evaluates a string "
                        "that is an annotation or a type by name later",
                        file.location_of_node(node),
                    )
                if node.value.strip() != name:
                    raise self.dynamic_access(
                        f"the string {node.value!r} in {other.path}, which reads as code that a library such as "
                        "typing.get_type_hints may evaluate,",
                        other.location_of_node(node),
                    )

    def dynamic_access(
        self, description: str, location: Location | None
    ) -> RefusalError:
        return RefusalError(
            ExtractMethodCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may see or use the new module name {self.new_name} by its spelling.",
            location,
        )

    def check_no_star_import_involves_the_name(self) -> None:
        """`from m import *` in this module could bind the name too, and one of this module elsewhere would bind it there."""
        name, file, context = self.new_name, self.file, self.context
        location = star_import_that_may_bind(context, file, name)
        if location is not None:
            raise RefusalError(
                ExtractMethodCodes.STAR_IMPORT_MAY_BIND_FUNCTION_NAME,
                f"This star import may bind {name} as well: its module is not proven to lack the name.",
                location,
                "Choose another name.",
            )
        if self.star_import_leaves_out_the_name() or is_spelled_nowhere(
            self.workspace, name
        ):
            return
        for use in context.bindings.dynamic_name_uses():
            if use.kind == "star-import" and (
                file.module_key in self.context.bindings.modules_of_star_import(use)
            ):
                raise RefusalError(
                    ExtractMethodCodes.STAR_IMPORT_MAY_BIND_FUNCTION_NAME,
                    f"This star import would bind {name} in {use.file} as well.",
                    context.file(use.file).location_of_offsets(
                        use.start_offset, use.end_offset
                    ),
                    "Choose a name that starts with an underscore, or one that __all__ does not list.",
                )

    def star_import_leaves_out_the_name(self) -> bool:
        """Whether `from module import *` is proven not to bind the new name.

        Without `__all__`, it binds the names that do not start with an underscore. With one, it binds what it lists:
        that is known only when the file spells `__all__` once, in a statement of the module that assigns it a list or
        tuple of string literals, and nothing can set it by its spelling.
        """
        name, file, context = self.new_name, self.file, self.context
        spelled = [
            node
            for identifier, node in _identifiers_in(file.tree)
            if identifier == "__all__"
        ]
        meanings = context.bindings.meanings
        if (
            why_global_may_be_set_from_outside(context, file, "__all__") is not None
            or meanings.why_dunder_all_may_be_set_elsewhere(file.module_key) is not None
        ):
            return False
        if not spelled:
            return name.startswith("_")
        if len(spelled) != 1:
            return False
        for statement in file.tree.body:
            if (
                isinstance(statement, ast.Assign)
                and len(statement.targets) == 1
                and statement.targets[0] is spelled[0]
                and isinstance(statement.value, (ast.List, ast.Tuple))
                and all(
                    isinstance(element, ast.Constant) and isinstance(element.value, str)
                    for element in statement.value.elts
                )
            ):
                return name not in [element.value for element in statement.value.elts]
        return False

    # ---- generating the text ----

    def module_level_statement(self) -> ast.stmt:
        node: ast.AST = self.selection.anchor
        while not isinstance(self.parents.get(id(node)), ast.Module):
            node = self.parents[id(node)]
        assert isinstance(node, ast.stmt)
        return node

    def offset_of_new_function(self) -> int:
        """The start of the line of the module-level statement that holds the selection, or of the comments above it.

        A decorator or a class body can call the enclosing function while that statement still runs, so the new
        function is defined before it.
        """
        statement = self.module_level_statement()
        start = statement_start(self.file, statement)
        line_start = self.file.line_start_offset(
            self.file.position_of_offset(start).line
        )
        if self.text[line_start:start].strip() != "":
            raise self.refuse(
                RefusalCodes.INVALID_SELECTION,
                "The statement of the module that holds the selection does not start its line, so there is no line "
                "before it for the new function.",
            )
        offset = self.after_lines_that_python_reads_by_position(
            start_including_comments_above(self.file, statement)
        )
        if continues_the_line_before(self.file, offset) or continues_the_line_before(
            self.file, line_start
        ):
            raise self.refuse(
                RefusalCodes.INVALID_SELECTION,
                "The statement of the module that holds the selection continues the line before it, after a "
                "backslash, so there is no line before it for the new function.",
            )
        return offset

    def after_lines_that_python_reads_by_position(self, offset: int) -> int:
        """Past a `#!` line and an encoding declaration, which mean something only on the first two lines of a file."""
        line = self.file.position_of_offset(offset).line
        while line <= min(_LINES_OF_ENCODING_DECLARATION, self.file.line_count - 1):
            end = self.file.line_start_offset(line + 1)
            text = self.text[self.file.line_start_offset(line) : end]
            if not (text.startswith("#!") or _ENCODING_DECLARATION.match(text)):
                break
            line += 1
        return self.file.line_start_offset(line)

    def definition_and_call(self, plan: Plan) -> tuple[str, str]:
        arguments = ", ".join(self.spelling(symbol) for symbol in plan.parameters)
        newline = newline_of(self.text)
        header = f"def {self.new_name}({arguments}):{newline}"
        call = f"{self.new_name}({arguments})"
        first_line = self.file.position_of_offset(self.start).line
        if not self.is_statements:
            line_text = self.text[self.file.line_start_offset(first_line) : self.start]
            indentation = line_text[: len(line_text) - len(line_text.lstrip(" \t"))]
            unit = "\t" if "\t" in indentation else _INDENT_UNIT
            expression = self.selection.expression
            body = reindented_expression(self.file, expression, unit)
            if not is_the_same_without_parentheses(body, expression):
                body = reindented_expression(self.file, expression, unit * 2)
            if (
                has_line_break(body) or isinstance(expression, newer_syntax.NamedExpr)
            ) and not is_fully_parenthesized(body):
                body = f"({body})"
            parent = self.parents.get(id(expression))
            is_sole_generator_argument = (
                isinstance(expression, ast.GeneratorExp)
                and isinstance(parent, ast.Call)
                and len(parent.args) == 1
                and not parent.keywords
                and parent.args[0] is expression
            )
            if is_sole_generator_argument:
                call = f"({call})"  # the generator expression's parentheses were those of the call
            elif self.start > 0 and ("a" + self.text[self.start - 1]).isidentifier():
                call = " " + call  # as in `return"text"`
            return f"{header}{unit}return {body}", call
        prefix = self.indentation_of_whole_statements()
        unit = "\t" if "\t" in prefix else _INDENT_UNIT
        continuation_lines = string_continuation_lines(self.text)
        pieces = []
        region = self.text[self.start : self.region_end]
        for index, line in enumerate(lines_with_endings(region)):
            content = line.rstrip("\r\n")
            ending = line[len(content) :]
            if index == 0:
                pieces.append(unit + content + ending)
            elif content.strip() == "" or first_line + index in continuation_lines:
                pieces.append(line)
            elif content.startswith(prefix):
                pieces.append(unit + content[len(prefix) :] + ending)
            else:
                pieces.append(unit + content.lstrip(" \t") + ending)
        definition = header + "".join(pieces)
        if plan.returned:
            returned = ", ".join(self.spelling(symbol) for symbol in plan.returned)
            definition += f"{newline}{unit}return {returned}"
        return definition, self.calling_statement(plan, call)

    def rewrite(self, plan: Plan) -> Result:
        self.check_no_string_becomes_the_docstring()
        definition, call = self.definition_and_call(plan)
        insert_at = self.offset_of_new_function()
        newline = newline_of(self.text)
        insertion = self.workspace.edit(
            self.file.path, insert_at, insert_at, definition + newline + newline
        )
        replacement = self.workspace.edit(
            self.file.path, self.start, self.region_end, call
        )
        edits = [insertion, replacement]
        new_workspace = verify_edits(
            self.workspace,
            edits,
            edited_regions_are_rewritten=True,
            returned_imports=self.imports_returned_by(plan),
        )
        generated = self.verify_no_captures(
            new_workspace, insert_at, "def", self.new_name, plan
        )
        assert isinstance(generated, ast.FunctionDef)
        call_start = self.start + len(insertion.new_text)
        self.verify_function_and_call(
            new_workspace,
            edits,
            generated,
            plan,
            (insert_at, insert_at + len(insertion.new_text)),
            (call_start, call_start + len(call)),
        )
        return Success(self.workspace.root_text, tuple(edits), tuple(self.warnings))

    # ---- verification ----

    def verify_function_and_call(
        self,
        new_workspace: Workspace,
        edits: list[TextEdit],
        generated: ast.FunctionDef,
        plan: Plan,
        definition_span: tuple[int, int],
        call_span: tuple[int, int],
    ) -> None:
        """The new function holds the selection's code, the call is where the selection was, and nothing else changed."""
        new_file = new_workspace.file(self.file.path)
        after = analyze_workspace(new_workspace)
        new_scope = after.modules[new_file.module_key].scope_of(generated)
        assert new_scope is not None

        def inner(symbol: Symbol) -> Symbol:
            return self.symbol_in_generated_function(new_scope, symbol)

        check = self.moved_code_check(after, edits, new_scope, plan)
        if (
            not any(generated is statement for statement in new_file.tree.body)
            or generated.decorator_list
            or generated.returns
            or getattr(generated, "type_params", None)
            or generated.args.defaults
            or generated.args.kw_defaults
            or any(argument.annotation for argument in generated.args.args)
        ):
            raise moved_code_changed(
                "the new function is not a plain function of the module, whose definition evaluates nothing."
            )
        check.accept_generated(
            generated, OccurrenceRole.DEFINITION, self.function_symbol
        )
        old_roots = self.selected_roots()
        call_site = _node_at(new_file, call_span, self.is_statements)
        if call_site is None:
            raise moved_code_changed("the call is not where the selection was.")
        if self.is_statements:
            if len(generated.body) < len(old_roots):
                raise moved_code_changed("the new function has fewer statements.")
            for old_root, new_root in zip(old_roots, generated.body):
                check.compare(old_root, new_root)
            call: ast.AST = self.verify_names_passed_back(
                check, call_site, generated.body[len(old_roots) :], plan, inner
            )
        else:
            only = generated.body[0]
            if (
                len(generated.body) != 1
                or not isinstance(only, ast.Return)
                or only.value is None
            ):
                raise moved_code_changed(
                    "the new function is not one return statement."
                )
            check.compare(old_roots[0], only.value)
            call = call_site
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
            raise moved_code_changed("the new function is not called by its name.")
        check.accept_generated(call.func, OccurrenceRole.READ, self.function_symbol)
        self.verify_arguments_are_the_parameters(check, generated, call, plan, inner)
        check.check_every_name_is_accounted_for([definition_span, call_span])
        uses = after.occurrences_of(self.function_symbol)
        if len(uses) != 2 or any(use.alternatives for use in uses):
            raise moved_code_changed(
                f"{self.new_name} is not only the new function and its one call."
            )
        self.verify_rest_of_module_is_unchanged(new_file, generated, call_site)

    def verify_rest_of_module_is_unchanged(
        self, new_file: SourceFile, generated: ast.FunctionDef, call_site: ast.AST
    ) -> None:
        """Without the new function, and with the selection back in place of the call, the module is the one it was."""
        old_roots = self.selected_roots()
        is_statements = self.is_statements
        position = _position(call_site)

        class SelectionForCall(ast.NodeTransformer):
            def visit(self, node: ast.AST) -> ast.AST | list[ast.AST]:
                if type(node) is type(call_site) and _position(node) == position:
                    return old_roots if is_statements else old_roots[0]
                return self.generic_visit(node)

        tree = copy.deepcopy(new_file.tree)
        tree.body = [
            statement
            for statement in tree.body
            if _position(statement) != _position(generated)
        ]
        restored = SelectionForCall().visit(tree)
        if syntax_trees.dump(restored) != syntax_trees.dump(self.file.tree):
            raise moved_code_changed(
                "the module is not the same as before once the call is read as the selection."
            )


def _strings_spelling_the_module_and_the_name(
    workspace: Workspace, file: SourceFile, name: str
) -> Iterator[tuple[SourceFile, ast.Constant]]:
    """`pickle.loads(b"cprices\\ntax\\n.")` imports the module by its name and reads the name, both spelled in one string.

    The opcode before the name of the module is a letter, so only the end of the name of the module is a word boundary.
    """
    module_names = _module_names_with_their_packages(file)
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if not isinstance(node, ast.Constant):
                continue
            if isinstance(node.value, bytes):
                text = node.value.decode("latin-1")
            elif isinstance(node.value, str):
                text = node.value
            else:
                continue
            names_the_module = any(
                re.search(re.escape(module) + r"(?![\w.])", text)
                for module in module_names
            )
            if names_the_module and re.search(
                r"(?<!\w)" + re.escape(name) + r"(?!\w)", text
            ):
                yield other, node


def _module_names_with_their_packages(file: SourceFile) -> set[str]:
    return {
        ".".join(parts[:length])
        for name in (file.module_key, *names_the_file_may_be_imported_as(file))
        for parts in [name.split(".")]
        for length in range(1, len(parts) + 1)
    }


def _strings_naming_the_module(
    workspace: Workspace, file: SourceFile
) -> Iterator[tuple[SourceFile, ast.Constant]]:
    """`ForwardRef("tax", module="prices")` and `pydoc.locate` import the module, or a package that holds it, by the name
    in the string, where the tool does not follow it.
    """
    dotted_names = _module_names_with_their_packages(file)
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value.strip() in dotted_names
            ):
                yield other, node


def _position(node: ast.AST) -> tuple[int, int, int, int]:
    return (
        getattr(node, "lineno", -1),
        getattr(node, "col_offset", -1),
        getattr(node, "end_lineno", -1),
        getattr(node, "end_col_offset", -1),
    )


def _node_at(
    file: SourceFile, span: tuple[int, int], is_statement: bool
) -> ast.AST | None:
    """The statement that fills the span, or the call that does (leaving out a space or parentheses around it)."""
    start, end = span
    text = file.text
    while start < end and text[start] in " (":
        start += 1
    while (
        end > start
        and text[end - 1] == ")"
        and text[start:end].count("(") < text[start:end].count(")")
    ):
        end -= 1
    wanted = ast.stmt if is_statement else ast.Call
    for node in ast.walk(file.tree):
        if (
            isinstance(node, wanted)
            and file.start_offset(node) == start
            and file.end_offset(node) == end
        ):
            return node
    return None


@returning_refusals
def extract_method(request: ExtractMethodRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    return _MethodExtraction(request, workspace).extract()


def _add_method_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--new-name", required=True, help="the name of the new function"
    )
    add_option_for_repeated_truth_tests(command)


DESCRIPTOR = RefactoringDescriptor(
    name="extract-method",
    help="move a selection into a new function of the module, and call it in its place",
    location_kind=OverRange("the selection"),
    request_class=ExtractMethodRequest,
    run=extract_method,
    request_from_options=lambda location, options: ExtractMethodRequest(
        location.file,
        location.start,
        location.end,
        required_name(options, "newName"),
        location.selection_pattern,
        true_or_false_option(options, ALLOW_REPEATED_TRUTH_TESTS_OPTION),
    ),
    add_command_line_options=_add_method_options,
    request_from_command_line=lambda location, arguments: ExtractMethodRequest(
        location.file,
        location.start,
        location.end,
        arguments.new_name,
        location.selection_pattern,
        arguments.allow_repeated_truth_tests,
    ),
    is_experimental=False,
)
