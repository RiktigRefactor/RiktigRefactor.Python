"""Extract Method: moves a selection into a new module-level function, and calls it where the selection was.

It is Extract Non-capturing Lambda / IIFE with a name and a new home (the specification's refactorings/extract-method.md,
Python section): the selection, its preconditions, and its data flow are those of riktigrefactor.extract_iife. Only the
place of the function changes, so this module adds what the name and the new place need; see docs/extract-method.md.
"""

import argparse
import ast
import keyword
import re
import unicodedata
from pathlib import Path

from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    find_dynamic_access,
    module_objects_from_strings,
)
from riktigrefactor.extract_iife import Extraction, Plan
from riktigrefactor.module_attributes import attributes_reaching_the_namespace
from riktigrefactor.module_import_effects import (
    imports_that_may_reach_by_another_module_name,
    names_of_submodules,
    names_the_file_may_be_imported_as,
)
from riktigrefactor.moved_code import moved_code_changed
from riktigrefactor.names_in_build_files import build_file_mentioning, module_spelling
from riktigrefactor.names_in_strings import (
    code_that_is_not_analyzed,
    find_strings_naming_globals,
)
from riktigrefactor.names_of_test_frameworks import (
    module_name_role,
    pytest_name_role,
    uses_pytest,
)
from riktigrefactor.names_set_from_outside import (
    may_be_a_builtin,
    star_import_that_may_bind,
    why_global_may_be_set_from_outside,
)
from riktigrefactor.protocol import (
    DynamicAccess,
    ExtractMethodRequest,
    Location,
    Position,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    required_name,
)
from riktigrefactor.rename import names_in_expression, workspace_imports_main
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Scope,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_files import _DIRECTORIES_NEVER_READ, is_link
from riktigrefactor.source_statements import (
    is_fully_parenthesized,
    lines_with_endings,
    newline_of,
    start_including_comments_above,
    statement_start,
    string_continuation_lines,
)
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


def _check_function_name(name: str) -> None:
    def invalid(why: str) -> RefusalError:
        return RefusalError(
            ExtractMethodCodes.INVALID_FUNCTION_NAME,
            f"{name!r} {why}.",
            suggestion="Choose another name.",
        )

    if not isinstance(name, str) or not name.isidentifier():
        raise invalid("is not a valid identifier")
    if keyword.iskeyword(name) or keyword.issoftkeyword(name):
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
    """Whether the identifier is the name, or a private name that some class mangles to it (`__x` to `_Class__x`)."""
    return identifier == name or (
        _is_private_name(identifier)
        and name.startswith("_")
        and name.endswith(identifier)
        and len(name) > len(identifier) + 1
    )


def _identifiers_in(root: ast.AST):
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


class _MethodExtraction(Extraction):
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
                "it is the name of a submodule, whose import binds the same name"
            )
        self.check_no_star_import_involves_the_name()
        role = module_name_role(name)
        pytest_use = uses_pytest(self.workspace)
        if role is None and pytest_use.may_run:
            role = pytest_name_role(name, pytest_use.collected_names_are_configured)
            if role is not None:
                role = f"pytest finds a function of a module by its name, {role}"
        elif role is not None:
            role = f"unittest finds a function of a module by its name, {role}"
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
        for description, occurrence, takes_a_module_name in module_objects_from_strings(
            context
        ):
            if takes_a_module_name and _gets_a_module_outside_the_workspace(
                context, occurrence
            ):
                continue
            raise self.dynamic_access(
                f"{description} gives a module whose names the tool does not follow, and so",
                context.file(occurrence.file).location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )
        for found in find_strings_naming_globals(context, [self.function_symbol]):
            raise self.dynamic_access(found.description, found.location)
        for other, node in _strings_importing_the_module(self.workspace, file):
            raise self.dynamic_access(
                f"the string in {other.path} that imports the module, which may be code that another Python runs,",
                other.location_of_node(node),
            )
        for path in _files_that_are_not_source_importing_the_module(
            self.workspace, file
        ):
            raise self.dynamic_access(
                f"the text of {path} that imports the module, which may be code that another Python runs,",
                Location(path, Position(1, 1), Position(1, 1)),
            )
        for found in code_that_is_not_analyzed(context):
            raise self.dynamic_access(
                f"{found.description}, which the tool does not analyze,",
                found.location,
            )
        for other, node, spelling in _reads_of_code_objects(self.workspace):
            raise self.dynamic_access(
                f"a read of {spelling} in {other.path}, which can run a function with globals that lack the name,",
                other.location_of_node(node),
            )
        set_from_outside = why_global_may_be_set_from_outside(context, file, name)
        if set_from_outside is not None:
            raise taken(*set_from_outside)
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and name in names_in_expression(node.value)
            ):
                raise taken(
                    "a string of the file reads as code that uses the name, and Python evaluates a string that is "
                    "an annotation or a type by name later",
                    file.location_of_node(node),
                )
        for other, node in _module_objects_used_as_values_through_packages(
            context, file
        ):
            raise self.dynamic_access(
                f"the module object that {ast.unparse(node)} in {other.path} gives, which the tool does not follow,",
                other.location_of_node(node),
            )
        for other, node in _strings_that_may_evaluate_to_the_module(
            self.workspace, file
        ):
            raise self.dynamic_access(
                f"the string {node.value!r} in {other.path}, which typing.get_type_hints and the like evaluate to the "
                "module object,",
                other.location_of_node(node),
            )
        for other, node in _strings_naming_the_module(self.workspace, file):
            raise self.dynamic_access(
                f"the string {node.value!r} in {other.path}, with which a library such as pydoc can import the module "
                "and list its names,",
                other.location_of_node(node),
            )
        for other, node in _namespaces_of_scopes(self.workspace):
            raise self.dynamic_access(
                f"{ast.unparse(node)} in {other.path}, whose values can be a module object that the tool does not "
                "follow from there,",
                other.location_of_node(node),
            )
        for other, node in _reads_of_attributes_named_modules(self.workspace):
            raise self.dynamic_access(
                f"{ast.unparse(node)} in {other.path}, which can be sys.modules reached through another object,",
                other.location_of_node(node),
            )
        for other, node in _strings_naming_attributes_that_reach_a_module(
            self.workspace
        ):
            raise self.dynamic_access(
                f"the string {node.value!r} in {other.path}, which getattr and its relatives can read as an attribute,",
                other.location_of_node(node),
            )
        for other, node in _starts_of_another_python(self.workspace):
            raise self.dynamic_access(
                f"another Python that {other.path} may start, with code that the tool does not see,",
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
        if self.star_import_leaves_out_the_name():
            return
        for use in context.bindings.dynamic_name_uses():
            if use.kind == "star-import" and use.detail == file.module_key:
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
        mentioned_in_strings = any(
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "__all__" in node.value
            for node in ast.walk(file.tree)
        )
        if (
            mentioned_in_strings
            or why_global_may_be_set_from_outside(context, file, "__all__") is not None
            or self.some_file_reaches_dunder_all_of_a_module()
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

    def some_file_reaches_dunder_all_of_a_module(self) -> bool:
        """`lib.__all__.append(name)` and `from lib import __all__` give code the list itself, which it can change."""
        return any(
            (isinstance(node, ast.Attribute) and node.attr == "__all__")
            or (
                isinstance(node, ast.ImportFrom)
                and any(alias.name == "__all__" for alias in node.names)
            )
            for other in self.workspace.files.values()
            for node in ast.walk(other.tree)
        )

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
        return self.after_lines_that_python_reads_by_position(
            start_including_comments_above(self.file, statement)
        )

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
            body = self.text[self.start : self.end]
            spans_lines = "\n" in body or "\r" in body
            if (
                spans_lines or isinstance(expression, ast.NamedExpr)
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
            call = f"{returned} = {call}"
        return definition, call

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
        return Success(self.workspace.root_text, tuple(edits))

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
            for old_root, new_root in zip(old_roots, generated.body, strict=False):
                check.compare(old_root, new_root)
            call = self.verify_names_passed_back(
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
            def visit(self, node: ast.AST):
                if type(node) is type(call_site) and _position(node) == position:
                    return old_roots if is_statements else old_roots[0]
                return self.generic_visit(node)

        tree = ast.parse(new_file.text)
        tree.body = [
            statement
            for statement in tree.body
            if _position(statement) != _position(generated)
        ]
        restored = SelectionForCall().visit(tree)
        if ast.dump(restored) != ast.dump(self.file.tree):
            raise moved_code_changed(
                "the module is not the same as before once the call is read as the selection."
            )


_IMPORT_WORDS = frozenset({"import", "__import__", "import_module"})
_WORD = re.compile(r"\w+")


def _names_of_the_module(file: SourceFile) -> set[str]:
    return {
        part
        for name in (file.module_key, *names_the_file_may_be_imported_as(file))
        for part in name.split(".")
    }


def _may_import(text: str, names: set[str]) -> bool:
    words = set(_WORD.findall(text))
    return not words.isdisjoint(_IMPORT_WORDS) and not words.isdisjoint(names)


def _strings_importing_the_module(workspace: Workspace, file: SourceFile):
    """`python -c "import prices; print(dir(prices))"`, or the same code given to another Python on its input."""
    names = _names_of_the_module(file)
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and _may_import(node.value, names)
            ):
                yield other, node


_LARGEST_TEXT_READ = 1_000_000
_WORDS_OF_TOOLS_LISTING_A_MODULE = frozenset({"pydoc", "help", "inspect"})
"""`python -m pydoc prices`, `help('prices')`, and `python -m inspect prices` import the module by its name."""


def _files_that_are_not_source_importing_the_module(
    workspace: Workspace, file: SourceFile
):
    """`python -c "import prices; ..."` in a Makefile, `tox.ini`, or a workflow, and `>>> import prices` in a text file
    that `python -m doctest` runs: code there, which the tool does not analyze, can list the names of the module.
    Hidden directories such as `.github` are read too.
    """
    names = _names_of_the_module(file)
    analyzed = set(workspace.files) | set(workspace.scripts)
    root = Path(workspace.root)
    pending = [root] if root.is_dir() else []
    while pending:
        for entry in sorted(pending.pop().iterdir()):
            if is_link(entry) or entry.name in _DIRECTORIES_NEVER_READ:
                continue
            if entry.is_dir():
                if not (entry / "pyvenv.cfg").exists():
                    pending.append(entry)
                continue
            path = entry.relative_to(root).as_posix()
            if path in analyzed or entry.stat().st_size > _LARGEST_TEXT_READ:
                continue
            text = entry.read_bytes().decode("utf-8", errors="replace")
            words = set(_WORD.findall(text))
            if not words.isdisjoint(names) and not words.isdisjoint(
                _IMPORT_WORDS | _WORDS_OF_TOOLS_LISTING_A_MODULE
            ):
                yield path


_NAMES_GIVING_A_CODE_OBJECT = frozenset(
    {
        "__code__",
        "gi_code",
        "cr_code",
        "ag_code",
        "f_code",
        "codeobj",
        "_get_code_object",
        "register_callback",
    }
)
"""Of functions, generators, coroutines, async generators, frames, `dis.Bytecode`, and `dis`; `sys.monitoring` gives
its callbacks code objects."""


def _reads_of_code_objects(workspace: Workspace):
    """`types.FunctionType(f.__code__, other_globals)` runs the code of a function with globals that lack the new name."""
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr in _NAMES_GIVING_A_CODE_OBJECT
            ):
                yield other, node, node.attr
            elif (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value in _NAMES_GIVING_A_CODE_OBJECT
            ):
                yield other, node, node.value


def _gets_a_module_outside_the_workspace(
    context: AnalyzedWorkspace, occurrence: Occurrence
) -> bool:
    """`__import__("os")`: an absolute module name whose top package is no module of the workspace gives no module of it."""
    call = context.parents.of(context.file(occurrence.file), occurrence.node)
    if not (isinstance(call, ast.Call) and call.func is occurrence.node and call.args):
        return False
    argument = call.args[0]
    if not (isinstance(argument, ast.Constant) and isinstance(argument.value, str)):
        return False
    top_package = argument.value.partition(".")[0]
    names_of_the_workspace = {"__main__"} | {
        name.partition(".")[0]
        for file in context.workspace.files.values()
        for name in (file.module_key, *names_the_file_may_be_imported_as(file))
    }
    return top_package.isidentifier() and top_package not in names_of_the_workspace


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
    ),
    add_command_line_options=_add_method_options,
    request_from_command_line=lambda location, arguments: ExtractMethodRequest(
        location.file,
        location.start,
        location.end,
        arguments.new_name,
        location.selection_pattern,
    ),
)


def _spelling(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _namespaces_of_scopes(workspace: Workspace):
    """`globals()`, `locals()`, and `vars()`, anywhere: a value in the namespace of a scope can be a module object, such as
    one that an import bound there, and the tool does not follow it from there to a listing of its names.
    """
    for other in workspace.files.values():
        calls_of_vars_with_an_object = {
            id(node.func)
            for node in ast.walk(other.tree)
            if isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords
        }
        for node in ast.walk(other.tree):
            spelling = _spelling(node)
            if spelling in ("globals", "locals") or (
                spelling == "vars" and id(node) not in calls_of_vars_with_an_object
            ):
                yield other, node


def _reads_of_attributes_named_modules(workspace: Workspace):
    """`os.sys.modules`: the tool knows `sys.modules` by the import of sys, and another module, or any object, can hold
    the sys module too.
    """
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if isinstance(node, ast.Attribute) and node.attr == "modules":
                yield other, node


_ATTRIBUTES_REACHING_A_MODULE = _NAMES_GIVING_A_CODE_OBJECT | {
    "__globals__",
    "f_globals",
    "modules",
}


def _strings_naming_attributes_that_reach_a_module(workspace: Workspace):
    """`getattr(f, "__globals__")` and `operator.attrgetter("__code__")` read what `f.__globals__` and `f.__code__` do."""
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value in _ATTRIBUTES_REACHING_A_MODULE
            ):
                yield other, node


_ATTRIBUTES_NAMING_THE_PYTHON_PROGRAM = frozenset(
    {"executable", "_base_executable", "orig_argv"}
)
_NAME_OF_A_PYTHON_PROGRAM = re.compile(
    r"(?:(?:i?python|pythonw|pypy|pydoc)[\d.]*|py|uvx?|pipx|pdm|poetry|hatch|conda|pixi|rye)(?:\.exe)?",
    re.IGNORECASE,
)


def _programs_that_the_command_runs(command: str) -> list[str]:
    """The name of the program that a command starts, without its directory, and the next word after `env`."""
    words = command.split()
    names = [re.split(r"[/\\]", word)[-1] for word in words[:2]]
    if names and names[0].lower() == "env":
        return names[:2]
    return names[:1]


def _starts_of_another_python(workspace: Workspace):
    """`subprocess.run([sys.executable], input=code)`: the code can be built at run time, or read from a file, so the tool
    cannot tell whether it imports the module and lists its names. The program is `sys.executable`, or a string that starts
    with the name or the path of a Python, or of a tool that runs one, such as `"python3"`, `"py -3"`, `"/usr/bin/env python3"`,
    or `"uv"`.
    """
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr in _ATTRIBUTES_NAMING_THE_PYTHON_PROGRAM
            ):
                yield other, node
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if any(
                    _NAME_OF_A_PYTHON_PROGRAM.fullmatch(program)
                    for program in _programs_that_the_command_runs(node.value)
                ):
                    yield other, node


def _names_with_their_packages(dotted_names: set[str]) -> set[str]:
    """`shop.catalog.prices` with `shop.catalog` and `shop`."""
    return {
        ".".join(parts[:length])
        for name in dotted_names
        for parts in [name.split(".")]
        for length in range(1, len(parts) + 1)
    }


def _module_objects_used_as_values_through_packages(
    context: AnalyzedWorkspace, file: SourceFile
):
    """`m = shop.prices` uses the module object as a value, as `m = prices` does, and so does `getattr(shop, name)`, since
    the package holds its submodules as attributes: code that gets the module object can list its names.
    """
    bindings = context.bindings
    modules = _names_with_their_packages({file.module_key})
    reaching_the_namespace = attributes_reaching_the_namespace()
    for other in context.workspace.files.values():
        attribute_bases = {
            id(node.value)
            for node in ast.walk(other.tree)
            if isinstance(node, ast.Attribute)
            and isinstance(node.ctx, ast.Load)
            and node.attr not in reaching_the_namespace
        }
        for node in ast.walk(other.tree):
            if (
                isinstance(node, ast.Name | ast.Attribute)
                and isinstance(node.ctx, ast.Load)
                and id(node) not in attribute_bases
                and any(
                    symbol.kind is SymbolKind.MODULE and symbol.module in modules
                    for symbol in bindings.meanings.of_expression(other, node).possible
                )
            ):
                yield other, node


def _strings_that_may_evaluate_to_the_module(workspace: Workspace, file: SourceFile):
    """`def describe(module: "prices")`: `typing.get_type_hints` evaluates the string in the globals of its file, where an
    import binds the name to the module object. `"prices.Item"` gives only what the module holds.
    """
    names = _names_of_the_module(file)
    for other in workspace.files.values():
        bound = set()
        for node in ast.walk(other.tree):
            if isinstance(node, ast.Import):
                bound |= {
                    alias.asname or alias.name.partition(".")[0]
                    for alias in node.names
                    if not names.isdisjoint(alias.name.split("."))
                }
            elif isinstance(node, ast.ImportFrom):
                bound |= {
                    alias.asname or alias.name
                    for alias in node.names
                    if alias.name in names
                    or not names.isdisjoint((node.module or "").split("."))
                }
        if not bound:
            continue
        for node in ast.walk(other.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and not bound.isdisjoint(_names_used_as_values(node.value))
            ):
                yield other, node


def _names_used_as_values(text: str) -> set[str]:
    """The names that the text reads as a Python expression, other than those it reads an attribute of."""
    if not re.search(r"[^\W\d]", text) or len(text) > 2000:
        return set()
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except (SyntaxError, ValueError):
        return set()
    attribute_bases = {
        id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Attribute)
    }
    return {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and id(node) not in attribute_bases
    }


def _strings_naming_the_module(workspace: Workspace, file: SourceFile):
    """`help("prices")`, `pydoc.resolve("prices")`, and `mock.patch.dict("prices.__dict__")` import the module, or a package
    that holds it, by the name in the string, and can list its names. A string such as `"prices.price"`, which names
    something that the module holds, does not count.
    """
    dotted_names = _names_with_their_packages(
        {file.module_key, *names_the_file_may_be_imported_as(file)}
    )
    reaching_the_namespace = attributes_reaching_the_namespace()
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            text = node.value.strip().rstrip(":")
            module, _, member = text.rpartition(".")
            if text in dotted_names or (
                module in dotted_names and member in reaching_the_namespace
            ):
                yield other, node
