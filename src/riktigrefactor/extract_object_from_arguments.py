"""Extract object from arguments (Introduce Parameter Object): groups parameters into a new frozen dataclass.

The specification's refactorings/extract-object-from-arguments.md, narrowed; see docs/extract-object-from-arguments.md.
"""

import argparse
import ast
import builtins
import copy
import inspect
import keyword
import re
import unicodedata
from dataclasses import dataclass

from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    find_dynamic_access,
    find_uses_of_the_spelling_outside_the_binding_model,
)
from riktigrefactor.module_import_effects import imports_that_may_reach_by_another_module_name
from riktigrefactor.protocol import (
    ExtractObjectFromArgumentsRequest,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    returning_refusals,
    parameter_object_options_from,
)
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import Occurrence, OccurrenceRole, Symbol, SymbolKind, analyze_workspace
from riktigrefactor.source_statements import newline_of, statement_fills_its_lines
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor


class ExtractObjectFromArgumentsCodes:
    """The refusal codes of Extract object from arguments (see refusal-codes.md)."""

    NOT_A_MODULE_FUNCTION = "not-a-module-function"
    PARAMETERS_NOT_GROUPABLE = "parameters-not-groupable"
    BODY_REBINDS_PARAMETER = "body-rebinds-parameter"
    CALL_NOT_CONVERTIBLE = "call-not-convertible"
    NAME_ALREADY_USED = "name-already-used"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_OPAQUE_STRING_NODES = tuple(getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name))
_ANNOTATIONS_THAT_DATACLASS_TREATS_SPECIALLY = re.compile(r"ClassVar|InitVar|KW_ONLY")


@dataclass
class _Call:
    node: ast.Call
    first_grouped: ast.expr | ast.keyword
    last_grouped: ast.expr | ast.keyword
    passes_a_keyword: bool


@returning_refusals
def extract_object_from_arguments(request: ExtractObjectFromArgumentsRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    return _Grouping(request, workspace).run()


class _Grouping:
    def __init__(self, request: ExtractObjectFromArgumentsRequest, workspace: Workspace) -> None:
        self.workspace = workspace
        self.context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
        self.bindings = self.context.bindings
        self.file: SourceFile = workspace.file(request.file)
        self.names = list(request.parameters)
        self.type_name = request.type_name
        self.parameter_name = request.parameter_name or re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", self.type_name).lower()
        self.function, self.symbol = self._function_at(self.file.offset_of_position(request.position))
        self.location = self.file.location_of_node(self.function)
        self.newline = newline_of(self.file.text)

    def refuse(self, code: str, message: str) -> RefusalError:
        return RefusalError(code, message, self.location)

    def run(self) -> Result:
        self.group = self._grouped_parameters()
        self._check_new_names()
        self.reads = self._reads_of_the_grouped_parameters()
        self.calls = self._calls()
        self._check_dynamic_access()
        self.dataclass_import_needed = not self._dataclass_is_already_imported()
        edits = self._edits()
        self._verify(edits)
        warnings = ()
        if not self.symbol.name.startswith("_"):
            warnings = (
                RefactoringWarning(
                    "function-may-be-used-outside-workspace",
                    f"{self.symbol.name} is public, so code outside the workspace may call it with the old parameters.",
                ),
            )
        return Success(self.workspace.root_text, edits, warnings)

    def _function_at(self, offset: int) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, Symbol]:
        at_cursor = self.bindings.occurrences_at_cursor(self.file.path, offset)
        if not at_cursor:
            raise RefusalError(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
        symbol = at_cursor[0].symbol
        definitions = self.bindings.binding_occurrences_of(symbol)
        if (
            symbol.is_module_global
            and symbol.module == self.file.module_key
            and len(definitions) == 1
            and definitions[0].role is OccurrenceRole.DEFINITION
            and definitions[0].node in self.file.tree.body
            and isinstance(definitions[0].node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not self.bindings.global_may_be_rebound_elsewhere(symbol)
        ):
            return definitions[0].node, symbol
        raise RefusalError(
            ExtractObjectFromArgumentsCodes.NOT_A_MODULE_FUNCTION,
            "The cursor is not on a function defined exactly once by a def directly in this file's module.",
        )

    def _grouped_parameters(self) -> list[ast.arg]:
        def not_groupable(why: str) -> RefusalError:
            return self.refuse(ExtractObjectFromArgumentsCodes.PARAMETERS_NOT_GROUPABLE, why)

        function = self.function
        if function.decorator_list or getattr(function, "type_params", None):
            raise not_groupable("The function has a decorator or type parameters.")
        if not statement_fills_its_lines(self.file, function):
            raise not_groupable("The function shares its lines.")
        parameters = function.args.args
        positions = sorted(i for i, parameter in enumerate(parameters) if parameter.arg in self.names)
        if not self.names or len(set(self.names)) != len(self.names) or len(positions) != len(self.names):
            raise not_groupable("Name each parameter once; only ordinary parameters (not *args, **kwargs, positional-only, or keyword-only) can be grouped.")
        if positions != list(range(positions[0], positions[-1] + 1)):
            raise not_groupable("The grouped parameters must be next to each other.")
        every_positional = [*function.args.posonlyargs, *parameters]
        first_with_default = len(every_positional) - len(function.args.defaults)
        if first_with_default < len(function.args.posonlyargs) + positions[0]:
            raise not_groupable("A parameter before the group has a default, and the new parameter has none.")
        self.first_index = len(function.args.posonlyargs) + positions[0]
        group = [parameters[i] for i in positions]
        for parameter in group:
            default = self._default_of(parameter)
            if default is not None and not isinstance(default, ast.Constant):
                raise not_groupable(f"The default of {parameter.arg} is not a constant.")
            if parameter.arg.startswith("__"):
                raise not_groupable(f"{parameter.arg} would be mangled in the new class.")
            if parameter.annotation is not None:
                if any(isinstance(n, ast.Name) and n.id in self.names for n in ast.walk(parameter.annotation)):
                    raise not_groupable(f"The annotation of {parameter.arg} would mean a field in the class body.")
                text = ast.unparse(parameter.annotation)
                has_effects = any(isinstance(n, (ast.Call, ast.NamedExpr, ast.Await)) for n in ast.walk(parameter.annotation))
                if has_effects or _ANNOTATIONS_THAT_DATACLASS_TREATS_SPECIALLY.search(text):
                    raise not_groupable(f"The annotation of {parameter.arg} would behave differently on a field.")
            elif self._module_binds("object") or "object" in self.names:
                raise not_groupable("The module binds `object`, which annotates a field of a parameter without annotation.")
        return group

    def _default_of(self, parameter: ast.arg) -> ast.expr | None:
        positional = [*self.function.args.posonlyargs, *self.function.args.args]
        index = positional.index(parameter) - (len(positional) - len(self.function.args.defaults))
        if index < 0:
            return None
        return self.function.args.defaults[index]

    def _module_binds(self, name: str) -> bool:
        symbol = Symbol(SymbolKind.BINDING, self.file.module_key, (), name)
        return bool(self.bindings.binding_occurrences_of(symbol))

    def _check_new_names(self) -> None:
        def used(why: str) -> RefusalError:
            return self.refuse(ExtractObjectFromArgumentsCodes.NAME_ALREADY_USED, why)

        for name in (self.type_name, self.parameter_name):
            if not name.isidentifier() or keyword.iskeyword(name) or name.startswith("__") or unicodedata.normalize("NFKC", name) != name:
                raise used(f"{name!r} is not a usable identifier.")
        if self.type_name == self.parameter_name:
            raise used("The type and the parameter need different names.")
        if hasattr(builtins, self.type_name) or any(
            o.source_name == self.type_name for o in self.bindings.occurrences_in_file(self.file.path)
        ):
            raise used(f"{self.type_name} is already used.")
        start, end = self.file.start_offset(self.function), self.file.end_offset(self.function)
        if any(
            o.source_name == self.parameter_name and start <= o.start_offset < end
            for o in self.bindings.occurrences_in_file(self.file.path)
        ):
            raise used(f"The function already uses {self.parameter_name}.")

    def _parameter_symbols(self) -> dict[Symbol, str]:
        module = self.bindings.module_of_file(self.file.path)
        return {module.occurrences_of_node(parameter)[0].symbol: parameter.arg for parameter in self.group}

    def _reads_of_the_grouped_parameters(self) -> list[Occurrence]:
        symbols = self._parameter_symbols()
        inside_strings = {
            id(inner)
            for node in ast.walk(self.function)
            if isinstance(node, _OPAQUE_STRING_NODES)
            for inner in ast.walk(node)
        }
        reads = []
        for occurrence in self.bindings.occurrences_in_file(self.file.path):
            is_grouped = occurrence.symbol in symbols or any(a in symbols for a in occurrence.alternatives)
            if not is_grouped or occurrence.role in (OccurrenceRole.PARAMETER, OccurrenceRole.KEYWORD_ARGUMENT):
                continue
            if occurrence.role is not OccurrenceRole.READ or occurrence.alternatives or id(occurrence.node) in inside_strings:
                raise self.refuse(
                    ExtractObjectFromArgumentsCodes.BODY_REBINDS_PARAMETER,
                    f"The body assigns, deletes, or declares {occurrence.source_name}, looks it up in a class body, or reads it in an f-string.",
                )
            reads.append(occurrence)
        return reads

    def _calls(self) -> list[_Call]:
        def not_convertible(why: str) -> RefusalError:
            return self.refuse(ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE, why)

        start, end = self.file.start_offset(self.function), self.file.end_offset(self.function)
        positional = [p.arg for p in [*self.function.args.posonlyargs, *self.function.args.args]]
        calls = []
        for occurrence in self.bindings.occurrences:
            candidates = (occurrence.symbol, *occurrence.alternatives)
            if not any(self.symbol in self.bindings.alias_chain(c) for c in candidates) or occurrence.node is self.function:
                continue
            if occurrence.file != self.file.path:
                raise not_convertible(f"{occurrence.file} uses the function; only calls in its own file are supported.")
            node = self.context.parents.of(self.file, occurrence.node)
            if not (isinstance(node, ast.Call) and node.func is occurrence.node) or occurrence.alternatives:
                raise not_convertible("The function is used other than by calling it.")
            if start <= occurrence.start_offset < end:
                raise not_convertible("The function calls itself.")
            if any(isinstance(a, ast.Starred) for a in node.args) or any(k.arg is None for k in node.keywords):
                raise not_convertible("A call unpacks arguments.")
            if not self._binds_to_the_parameters(node):
                raise not_convertible("A call does not match the parameters, so it raises.")
            written = sorted([*node.args, *node.keywords], key=self.file.start_offset)
            grouped_at = [
                index
                for index, argument in enumerate(written)
                if (argument.arg if isinstance(argument, ast.keyword) else _name_at(positional, node.args.index(argument)))
                in self.names
            ]
            if not grouped_at:
                raise not_convertible("A call passes none of the grouped parameters.")
            if grouped_at != list(range(grouped_at[0], grouped_at[-1] + 1)):
                raise not_convertible("A call writes other arguments between the grouped ones, which would reorder them.")
            grouped = [written[i] for i in grouped_at]
            passes_a_keyword = any(isinstance(argument, ast.keyword) for argument in grouped)
            calls.append(_Call(node, grouped[0], grouped[-1], passes_a_keyword))
        for first in calls:
            for second in calls:
                if first is not second and any(inner is second.node for inner in ast.walk(first.node)):
                    raise not_convertible("One call of the function is inside another.")
        return calls

    def _binds_to_the_parameters(self, call: ast.Call) -> bool:
        arguments = self.function.args
        positional = [*arguments.posonlyargs, *arguments.args]
        kinds = [(parameter, inspect.Parameter.POSITIONAL_ONLY, self._default_of(parameter)) for parameter in arguments.posonlyargs]
        kinds += [(parameter, inspect.Parameter.POSITIONAL_OR_KEYWORD, self._default_of(parameter)) for parameter in positional[len(kinds) :]]
        if arguments.vararg is not None:
            kinds.append((arguments.vararg, inspect.Parameter.VAR_POSITIONAL, None))
        kinds += [
            (parameter, inspect.Parameter.KEYWORD_ONLY, default)
            for parameter, default in zip(arguments.kwonlyargs, arguments.kw_defaults)
        ]
        if arguments.kwarg is not None:
            kinds.append((arguments.kwarg, inspect.Parameter.VAR_KEYWORD, None))
        signature = inspect.Signature(
            [
                inspect.Parameter(parameter.arg, kind, default=inspect.Parameter.empty if default is None else default)
                for parameter, kind, default in kinds
            ]
        )
        try:
            signature.bind(*call.args, **{k.arg: k.value for k in call.keywords})
        except TypeError:
            return False
        return True

    def _check_dynamic_access(self) -> None:
        for name in (self.symbol.name, self.type_name):
            for other, statement in imports_that_may_reach_by_another_module_name(self.workspace, self.file, name):
                raise RefusalError(
                    RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                    f"This import may reach {name} of {self.file.path} by a shorter module name, as when a directory "
                    "above it is an import root, which Extract object from arguments cannot follow.",
                    other.location_of_node(statement),
                )
        new_symbol = Symbol(SymbolKind.BINDING, self.file.module_key, (), self.type_name)
        for symbol in (self.symbol, new_symbol, *self._parameter_symbols()):
            for _, description, where in find_dynamic_access(self.context, [symbol]):
                raise RefusalError(
                    ExtractObjectFromArgumentsCodes.DYNAMIC_ACCESS_POSSIBLE,
                    f"{description} may use {symbol.name} by its spelling.",
                    where,
                )
        for description, where in find_uses_of_the_spelling_outside_the_binding_model(self.context, self.symbol.name):
            raise RefusalError(
                ExtractObjectFromArgumentsCodes.DYNAMIC_ACCESS_POSSIBLE, f"{description} may mean {self.symbol.name}.", where
            )

    def _dataclass_is_already_imported(self) -> bool:
        """Whether `dataclass` above the function is dataclasses.dataclass; refuses when it is something else."""
        symbol = Symbol(SymbolKind.BINDING, self.file.module_key, (), "dataclass")
        definitions = self.bindings.binding_occurrences_of(symbol)
        shadowed = any(path == "dataclasses.py" or path.endswith("/dataclasses.py") for path in self.workspace.files)
        if not shadowed:
            if not any(o.source_name == "dataclass" for o in self.bindings.occurrences_in_file(self.file.path)):
                return False
            for statement in self.file.tree.body[: self.file.tree.body.index(self.function)]:
                if (
                    len(definitions) == 1
                    and isinstance(statement, ast.ImportFrom)
                    and statement.module == "dataclasses"
                    and statement.level == 0
                    and definitions[0].node in statement.names
                ):
                    return True
        raise self.refuse(
            ExtractObjectFromArgumentsCodes.NAME_ALREADY_USED, "`dataclass` or `dataclasses` means something else here."
        )

    def _class_text(self) -> str:
        lines = ["@dataclass(frozen=True)", f"class {self.type_name}:"]
        for parameter in self.group:
            annotation = "object"
            if parameter.annotation is not None:
                annotation = self._source_of(parameter.annotation)
            default = self._default_of(parameter)
            suffix = "" if default is None else f" = {self._source_of(default)}"
            lines.append(f"    {parameter.arg}: {annotation}{suffix}")
        return self.newline.join(lines) + self.newline * 3

    def _source_of(self, node: ast.AST) -> str:
        return self.file.text[self.file.start_offset(node) : self.file.end_offset(node)]

    def _annotated_parameter(self) -> str:
        return f"{self.parameter_name}: {self.type_name}"

    def _edits(self) -> tuple[TextEdit, ...]:
        file = self.file
        edit = self.workspace.edit
        first_line = file.position_of_offset(file.start_offset(self.function)).line
        while first_line > 1 and file.text[file.line_start_offset(first_line - 1) :].startswith("#"):
            first_line -= 1
        class_offset = file.line_start_offset(first_line)
        class_text = self._class_text()
        edits = []
        if self.dataclass_import_needed:
            line = "from dataclasses import dataclass" + self.newline
            earlier = file.tree.body[: file.tree.body.index(self.function)]
            imports = [s for s in earlier if isinstance(s, (ast.Import, ast.ImportFrom))]
            if imports:
                after = file.position_of_offset(file.end_offset(imports[-1])).line + 1
                offset = file.line_start_offset(after)
                if offset == class_offset:
                    class_text = line + self.newline * 2 + class_text
                else:
                    edits.append(edit(file.path, offset, offset, line))
            else:
                class_text = line + self.newline * 2 + class_text
        edits.append(edit(file.path, class_offset, class_offset, class_text))
        start = file.start_offset(self.group[0])
        last_default = self._default_of(self.group[-1])
        end = file.end_offset(self.group[-1] if last_default is None else last_default)
        if "#" in file.text[start:end]:
            raise self.refuse(ExtractObjectFromArgumentsCodes.PARAMETERS_NOT_GROUPABLE, "A comment is among the grouped parameters.")
        edits.append(edit(file.path, start, end, self._annotated_parameter()))
        for read in self.reads:
            edits.append(edit(file.path, read.start_offset, read.end_offset, f"{self.parameter_name}.{read.source_name}"))
        for call in self.calls:
            first = file.start_offset(call.first_grouped)
            last = file.end_offset(call.last_grouped)
            prefix = f"{self.parameter_name}=" if call.passes_a_keyword else ""
            built = f"{prefix}{self.type_name}({file.text[first:last]})"
            edits.append(edit(file.path, first, last, built))
        return tuple(edits)

    def _verify(self, edits: tuple[TextEdit, ...]) -> None:
        """The new syntax tree is the old one with exactly the intended changes."""
        try:
            new_workspace = verify_edits(self.workspace, edits, edited_regions_are_rewritten=True)
        except RefusalError as error:
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                f"The text cannot be rewritten, perhaps because of parentheses around an argument: {error.message}",
            ) from error
        if ast.dump(self._expected_tree()) != ast.dump(new_workspace.file(self.file.path).tree):
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                "The text cannot be rewritten, perhaps because of parentheses around an argument.",
            )

    def _expected_tree(self) -> ast.Module:
        position = lambda node: (node.lineno, node.col_offset)
        read_positions = {position(read.node) for read in self.reads}
        calls = {(position(call.node), call.node.end_col_offset): call for call in self.calls}
        grouping = self

        class Rewrite(ast.NodeTransformer):
            def visit_Name(self, node: ast.Name):
                if position(node) in read_positions:
                    return ast.Attribute(ast.Name(grouping.parameter_name, ast.Load()), node.id, ast.Load())
                return node

            def visit_Call(self, node: ast.Call):
                call = calls.get((position(node), node.end_col_offset))
                self.generic_visit(node)
                if call is None:
                    return node
                wanted = set(grouping.names)
                positional = [p.arg for p in [*grouping.function.args.posonlyargs, *grouping.function.args.args]]
                first = grouping.first_index
                inner_args = [a for i, a in enumerate(node.args) if _name_at(positional, i) in wanted]
                inner_keywords = [k for k in node.keywords if k.arg in wanted]
                built = ast.Call(ast.Name(grouping.type_name, ast.Load()), inner_args, inner_keywords)
                outer_args = [a for i, a in enumerate(node.args) if _name_at(positional, i) not in wanted]
                outer_keywords = [k for k in node.keywords if k.arg not in wanted]
                if call.passes_a_keyword:
                    written_before = sum(
                        (k.lineno, k.col_offset) < position(call.first_grouped) for k in outer_keywords
                    )
                    outer_keywords.insert(written_before, ast.keyword(grouping.parameter_name, built))
                else:
                    outer_args.insert(first, built)
                return ast.Call(node.func, outer_args, outer_keywords)

        expected = copy.deepcopy(self.file.tree)
        index = self.file.tree.body.index(self.function)
        function = expected.body[index]
        expected = Rewrite().visit(expected)
        parameters = function.args.args
        start = self.function.args.args.index(self.group[0])
        parameters[start : start + len(self.group)] = [
            ast.arg(self.parameter_name, ast.Name(self.type_name, ast.Load()))
        ]
        defaults = function.args.defaults
        positional_count = len(self.function.args.posonlyargs) + len(self.function.args.args)
        first_with_default = positional_count - len(self.function.args.defaults)
        grouped_defaults = range(self.first_index, self.first_index + len(self.group))
        function.args.defaults = [
            default for i, default in enumerate(defaults) if first_with_default + i not in grouped_defaults
        ]
        new_class = ast.parse(self._class_text().replace("\r\n", "\n")).body
        expected.body[index:index] = new_class
        if self.dataclass_import_needed:
            imports = [i for i, s in enumerate(expected.body[:index]) if isinstance(s, (ast.Import, ast.ImportFrom))]
            at = imports[-1] + 1 if imports else index
            expected.body[at:at] = ast.parse("from dataclasses import dataclass").body
        return expected


def _name_at(positional_names: list[str], index: int) -> str | None:
    if index < len(positional_names):
        return positional_names[index]
    return None


def _add_parameter_object_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--parameter", action="append", required=True, help="a parameter to group (repeatable)")
    command.add_argument("--type-name", required=True)
    command.add_argument("--parameter-name")


DESCRIPTOR = RefactoringDescriptor(
    name="extract-object-from-arguments",
    help="group parameters of a function into a new frozen dataclass",
    location_kind=AtCursor(),
    request_class=ExtractObjectFromArgumentsRequest,
    run=extract_object_from_arguments,
    request_from_options=lambda location, options: ExtractObjectFromArgumentsRequest(
        location.file, location.start, *parameter_object_options_from(options), location.selection_pattern
    ),
    add_command_line_options=_add_parameter_object_options,
    request_from_command_line=lambda location, arguments: ExtractObjectFromArgumentsRequest(
        location.file,
        location.start,
        tuple(arguments.parameter),
        arguments.type_name,
        arguments.parameter_name,
        location.selection_pattern,
    ),
)
