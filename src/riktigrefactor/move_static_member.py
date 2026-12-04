"""Move static member: moves a `@staticmethod` or a literal class attribute from one closed class to another.

See docs/move-static-member.md. Every use of the member must be `Source.name`, which becomes `Target.name`.
The target class may be in another module of the workspace, or one that createTarget makes; then each file that uses the
member imports the target class, which is an import change (see allowImportChanges).
"""

import argparse
import ast
import copy
import re
import unicodedata

from riktigrefactor.closed_classes import symbol_of_class, why_class_definition_is_not_closed
from riktigrefactor.convert_to_instance_method import check_dynamic_access
from riktigrefactor.dynamic_access import AnalyzedWorkspace, sys_modules_reads
from riktigrefactor.make_method_static import check_staticmethod_is_the_builtin
from riktigrefactor.module_import_effects import (
    imports_that_may_reach_by_another_module_name,
    module_imported_from,
    why_first_import_may_have_effects,
)
from riktigrefactor.move_to_module import files_imported_by, is_docstring, path_of_new_module
from riktigrefactor.protocol import (
    ALLOW_IMPORT_CHANGES_OPTION,
    CREATE_TARGET_OPTION,
    Location,
    MoveStaticMemberRequest,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    returning_refusals,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor, required_name
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import OccurrenceRole, ScopeKind, Symbol, SymbolKind, analyze_workspace
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    statement_fills_its_lines,
    statement_start,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace

_STRING_WITH_SOURCE_TEXT_NODES = tuple(getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name))
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
IMPORT_CHANGE_WARNING = "import-change"
_KINDS_OF_NAME_THAT_STAY_VALID_IN_ANOTHER_MODULE = {
    SymbolKind.BUILTIN,
    SymbolKind.ATTRIBUTE,
    SymbolKind.KEYWORD_OF_BUILTIN,
    SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE,
}


class MoveStaticMemberCodes:
    """The refusal codes of Move static member (see refusal-codes.md)."""

    NOT_A_STATIC_MEMBER = "not-a-static-member"
    TARGET_NOT_USABLE = "target-not-usable"
    MEMBER_NAME_TAKEN = "member-name-taken"
    REFERENCE_NOT_MOVABLE = "reference-not-movable"
    MEMBER_NOT_MOVABLE = "member-not-movable"
    CLASS_NOT_CLOSED = "class-not-closed"
    NEW_IMPORT_NEEDED = "new-import-needed"
    IMPORT_CYCLE = "import-cycle"
    RE_EXPORT_POSSIBLE = "re-export-possible"


def _refuse(code: str, message: str, location: Location | None = None, suggestion: str | None = None) -> RefusalError:
    return RefusalError(code, message, location, suggestion)


@returning_refusals
def move_static_member(request: MoveStaticMemberRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    return _Move(workspace, request).run()


def _member_name_or_none(statement: ast.AST) -> str | None:
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
        return statement.targets[0].id
    if isinstance(statement, _FUNCTION_NODES):
        return statement.name
    return None


def _is_member_named(statement: ast.AST, name: str | None) -> bool:
    return name is not None and _member_name_or_none(statement) == name


def _is_literal(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return all(_is_literal(element) for element in node.elts)
    if isinstance(node, ast.Dict):
        return all(key is not None and _is_literal(key) for key in node.keys) and all(_is_literal(v) for v in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return isinstance(node.operand, ast.Constant)
    return False


def _body_indentation(file: SourceFile, class_node: ast.ClassDef) -> str:
    first = statement_start(file, class_node.body[0])
    return file.text[file.line_start_offset(file.position_of_offset(first).line) : first]


class _Move:
    def __init__(self, workspace: Workspace, request: MoveStaticMemberRequest) -> None:
        self.request = request
        self.allow_import_changes = request.allow_import_changes
        self.warnings: list[RefactoringWarning] = []
        source = workspace.file(request.file)
        module_part, _, self.target_class_name = request.target.rpartition(".")
        self.creates_target = False
        if module_part == "" or module_part == source.module_name:
            target_module_name = source.module_name
        elif module_part in workspace.modules:
            target_module_name = module_part
        elif request.create_target:
            self.creates_target = True
            target_module_name = module_part
            path = path_of_new_module(workspace, source, module_part)
            workspace = workspace.with_texts({path: ""})
        else:
            raise _refuse(
                MoveStaticMemberCodes.TARGET_NOT_USABLE,
                f"The module {module_part} is not in the workspace.",
                None,
                f"To create it next to {source.path}, set the option {CREATE_TARGET_OPTION} (--create-target).",
            )
        self.workspace = workspace
        self.context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
        self.source = workspace.file(request.file)
        if self.creates_target:
            self.target_module_name = module_part
            self.target = workspace.modules[module_part]
        elif target_module_name is None or target_module_name == self.source.module_name:
            self.target_module_name = self.source.module_name
            self.target = self.source
        else:
            self.target_module_name = target_module_name
            self.target = workspace.modules[target_module_name]
        self.member, self.source_class = self._member_at(self.source.offset_of_position(request.position))
        self.location = self.source.location_of_node(self.member)
        self.name = _member_name_or_none(self.member)
        self.is_cross_file = self.target is not self.source

    # --- finding things

    def refuse(self, code: str, why: str, where: Location | None = None, suggestion: str | None = None) -> RefusalError:
        return _refuse(code, why, where or self.location, suggestion)

    def _class_named_by(self, file: SourceFile, name: ast.Name) -> tuple[ast.ClassDef, SourceFile] | None:
        occurrences = self.context.bindings.module_of_file(file.path).occurrences_of_node(name)
        if len(occurrences) != 1:
            return None
        origin = self.context.bindings.origin_of(occurrences[0].symbol)
        definitions = self.context.bindings.binding_occurrences_of(origin)
        if len(definitions) != 1 or not isinstance(definitions[0].node, ast.ClassDef):
            return None
        defining_file = self.context.file(definitions[0].file)
        if definitions[0].node not in defining_file.tree.body:
            return None
        return definitions[0].node, defining_file

    def _member_at(self, offset: int) -> tuple[ast.stmt, ast.ClassDef]:
        file = self.source
        at_cursor = self.context.bindings.occurrences_at_cursor(file.path, offset)
        if not at_cursor:
            raise _refuse(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
        cursor = at_cursor[0]
        not_a_member = _refuse(
            MoveStaticMemberCodes.NOT_A_STATIC_MEMBER,
            "The cursor is not on a @staticmethod, a class attribute assigned once with =, or a use of one as "
            "Class.name, in a class at the top level of this file.",
        )
        if cursor.file != file.path:
            raise not_a_member
        node = cursor.node
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            found = self._class_named_by(file, node.value)
            if found is None or found[1] is not file:
                raise not_a_member
            statements = [s for s in found[0].body if _is_member_named(s, node.attr)]
            if len(statements) != 1:
                raise not_a_member
            return statements[0], found[0]
        statement = node
        if isinstance(node, ast.Name):
            statement = self.context.parents.of(file, node)
        parent = self.context.parents.of(file, statement)
        if isinstance(parent, ast.ClassDef) and statement in parent.body and parent in file.tree.body:
            if _is_member_named(statement, _member_name_or_none(statement)):
                return statement, parent
        raise not_a_member

    def _target_class(self) -> ast.ClassDef | None:
        """None when createTarget makes the module."""
        if self.creates_target:
            return None

        def not_usable(why: str) -> RefusalError:
            return self.refuse(MoveStaticMemberCodes.TARGET_NOT_USABLE, f"The target {self.request.target} {why}.")

        if self.target.is_package_initializer:
            raise not_usable("is a package, not a module")
        classes = [s for s in self.target.tree.body if isinstance(s, ast.ClassDef) and s.name == self.target_class_name]
        if len(classes) != 1:
            raise not_usable(f"has no class {self.target_class_name} defined once at the top level")
        if classes[0] is self.source_class:
            raise not_usable("is the class the member is already in")
        return classes[0]

    # --- the run

    def run(self) -> Result:
        name = self.name
        member_symbol = self._symbol_of_member()
        self._check_member_can_move(member_symbol)
        target_class = self._target_class()
        self._check_classes_are_closed(target_class)
        if target_class is not None:
            check_staticmethod_is_the_builtin(self.context, self.target, target_class, self.location)
        if not self.is_cross_file and self.source.tree.body.index(target_class) > self.source.tree.body.index(
            self.source_class
        ):
            raise self.refuse(
                MoveStaticMemberCodes.TARGET_NOT_USABLE,
                f"{target_class.name} is defined after {self.source_class.name}, so a use of the member could run "
                "before the target exists.",
            )
        self._check_name_is_free()
        references = self._references(target_class)
        check_dynamic_access(self.context, member_symbol, name)
        if self.is_cross_file:
            self._check_member_needs_nothing_from_its_module()
            self._check_nothing_exports_the_classes(target_class)
        imports_to_add = self._imports_to_add(references)
        edits = self._edits(references, imports_to_add, target_class)
        new_workspace = verify_edits(self.workspace, edits, edited_regions_are_rewritten=True)
        self._check_import_changes_are_unobservable(new_workspace, imports_to_add)
        self._verify_new_trees(new_workspace, references, imports_to_add, target_class)
        return Success(self.workspace.root_text, tuple(edits), tuple(self.warnings))

    def _symbol_of_member(self) -> Symbol:
        module = self.context.bindings.module_of_file(self.source.path)
        node = self.member
        if isinstance(self.member, ast.Assign):
            node = self.member.targets[0]
        return [o for o in module.occurrences_of_node(node) if o.role is not OccurrenceRole.READ][0].symbol

    def _check_member_can_move(self, member_symbol: Symbol) -> None:
        name, member, source_class, file = self.name, self.member, self.source_class, self.source

        def refuse(code: str, why: str, where: Location | None = None) -> RefusalError:
            return self.refuse(code, f"{name} {why}.", where)

        if name.startswith("__"):
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "has a private or special name, which Python mangles or looks up by spelling",
            )
        occurrences = self.context.bindings.occurrences_of(member_symbol)
        if (
            sum(1 for s in source_class.body if _is_member_named(s, name)) != 1
            or len(self.context.bindings.binding_occurrences_of(member_symbol)) != 1
        ):
            raise refuse(MoveStaticMemberCodes.NOT_A_STATIC_MEMBER, "is not bound exactly once in the class")
        if len(occurrences) != 1:
            raise refuse(MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE, "is used by its bare name in the class body")
        if not statement_fills_its_lines(file, member):
            raise _refuse(RefusalCodes.INVALID_SELECTION, "The member does not fill its own lines.", self.location)
        if len(source_class.body) == 1:
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE, "is the only statement of its class, which would be left empty"
            )
        if isinstance(member, ast.Assign):
            if not _is_literal(member.value):
                raise refuse(
                    MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                    "has a value that is not a literal, so moving it could change when it is evaluated or what its "
                    "names mean",
                )
            return
        is_plain_static = (
            isinstance(member, _FUNCTION_NODES)
            and len(member.decorator_list) == 1
            and isinstance(member.decorator_list[0], ast.Name)
            and member.decorator_list[0].id == "staticmethod"
        )
        if not is_plain_static:
            raise refuse(
                MoveStaticMemberCodes.NOT_A_STATIC_MEMBER,
                "is not decorated with only @staticmethod; a method with no decorator takes its receiver and is not "
                "static, so use Make method static first",
            )
        arguments = member.args
        all_arguments = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
        defaults = [*arguments.defaults, *(d for d in arguments.kw_defaults if d is not None)]
        if (
            getattr(member, "type_params", None)
            or member.returns is not None
            or any(a is not None and a.annotation is not None for a in all_arguments)
            or not all(isinstance(default, ast.Constant) for default in defaults)
        ):
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "has an annotation, type parameter or non-constant default, which would be evaluated at another time",
            )
        for node in ast.walk(member):
            used = []
            if isinstance(node, ast.Name):
                used = [node.id]
            elif isinstance(node, ast.Attribute):
                used = [node.attr]
            elif isinstance(node, ast.Global):
                used = ["global"]
            if any(
                unicodedata.normalize("NFKC", u) in ("super", "__class__", "global")
                or (u.startswith("__") and not u.endswith("__"))
                for u in used
            ):
                raise refuse(
                    MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                    "uses super, __class__, global, or a private name, which depend on the class or the class's name",
                    file.location_of_node(node),
                )

    def _check_classes_are_closed(self, target_class: ast.ClassDef | None) -> None:
        for class_node, file in ((self.source_class, self.source), (target_class, self.target)):
            if class_node is None:
                continue
            why = why_class_definition_is_not_closed(self.context, file, class_node)
            if why is not None:
                raise self.refuse(
                    MoveStaticMemberCodes.CLASS_NOT_CLOSED,
                    f"{class_node.name} {why}, so a subclass or another object might change which {self.name} is found.",
                    file.location_of_node(class_node),
                )

    def _check_name_is_free(self) -> None:
        for module in self.context.bindings.modules.values():
            for scope in module.scopes:
                if scope.kind is ScopeKind.CLASS and scope.node is not self.source_class and self.name in scope.bound_names:
                    raise self.refuse(
                        MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                        f"A class body binds {self.name}, which the moved member could hide or be hidden by.",
                        module.file.location_of_node(scope.node),
                    )
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.MatchClass) and self.name in node.kwd_attrs:
                    raise self.refuse(
                        MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                        f"A class pattern matches an attribute named {self.name}.",
                        file.location_of_node(node),
                    )

    def _references(self, target_class: ast.ClassDef | None) -> list[tuple[SourceFile, ast.Name]]:
        """The `Source` in each `Source.name`; refuses any other use of an attribute with the name."""
        name = self.name
        module_of = self.context.bindings.module_of_file
        references = []
        occurrences = [
            o for o in self.context.bindings.occurrences if o.symbol.kind is SymbolKind.ATTRIBUTE and o.symbol.name == name
        ]
        for occurrence in sorted(occurrences, key=lambda o: (o.file, o.start_offset)):
            use_file = self.context.file(occurrence.file)
            where = use_file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)

            def not_movable(why: str) -> RefusalError:
                return _refuse(MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE, f"This use of {name} {why}.", where)

            receiver = occurrence.node.value
            found = None
            if isinstance(receiver, ast.Name):
                found = self._class_named_by(use_file, receiver)
            if found is None or found[0] is not self.source_class:
                raise not_movable(
                    f"is not written {self.source_class.name}.{name}: a reference through an instance, self, cls or "
                    "another expression might find a subclass's or an instance's attribute instead"
                )
            if target_class is not None and use_file is self.target and use_file is not self.source:
                if use_file.start_offset(receiver) < use_file.end_offset(target_class):
                    raise not_movable(f"is before {target_class.name} is defined")
            node = self.context.parents.of(use_file, occurrence.node)
            module = module_of(use_file.path)
            while node is not None:
                if isinstance(node, _STRING_WITH_SOURCE_TEXT_NODES):
                    raise not_movable("is inside an f-string or template string, which can show its source text")
                scope = module.scope_of(node)
                if scope is not None and node is not use_file.tree and self.target_class_name in scope.bound_names:
                    raise not_movable(f"is in a scope that binds {self.target_class_name}, which would hide the target")
                node = self.context.parents.of(use_file, node)
            references.append((use_file, receiver))
        return references

    def _check_member_needs_nothing_from_its_module(self) -> None:
        if isinstance(self.member, ast.Assign):
            return
        start, end = self.source.start_offset(self.member), self.source.end_offset(self.member)
        for occurrence in self.context.bindings.occurrences_in_file(self.source.path):
            if occurrence.start_offset < start or occurrence.end_offset > end:
                continue
            if occurrence.symbol.kind in _KINDS_OF_NAME_THAT_STAY_VALID_IN_ANOTHER_MODULE:
                continue
            if occurrence.symbol.kind is SymbolKind.BINDING and occurrence.symbol.scope:
                continue
            raise self.refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                f"{self.name} uses {occurrence.source_name}, which means something in {self.source.path} that the target "
                "module might not have.",
                self.source.location_of_offsets(occurrence.start_offset, occurrence.end_offset),
            )

    def _check_nothing_exports_the_classes(self, target_class: ast.ClassDef | None) -> None:
        modules = {self.source.module_name, self.target_module_name}
        for file in self.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.ImportFrom) and any(a.name == "*" for a in node.names):
                    if module_imported_from(file, node) in modules:
                        raise self.refuse(
                            MoveStaticMemberCodes.RE_EXPORT_POSSIBLE,
                            "This import takes every name of a module that holds one of the classes, so it may "
                            "re-export it.",
                            file.location_of_node(node),
                        )
        for file in (self.source, self.target):
            for statement in file.tree.body:
                targets = []
                if isinstance(statement, ast.Assign):
                    targets = statement.targets
                elif isinstance(statement, (ast.AnnAssign, ast.AugAssign)):
                    targets = [statement.target]
                if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
                    raise self.refuse(
                        MoveStaticMemberCodes.RE_EXPORT_POSSIBLE,
                        f"{file.path} defines __all__, which lists what it exports.",
                        file.location_of_node(statement),
                    )
        checks = [(self.source, self.source_class.name)]
        if target_class is not None:
            checks.append((self.target, target_class.name))
        for file, class_name in checks:
            for other, statement in imports_that_may_reach_by_another_module_name(self.workspace, file, class_name):
                raise self.refuse(
                    RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                    f"This import may reach {class_name} of {file.path} by a shorter module name, as when a directory "
                    "above it is an import root, which Move static member cannot follow.",
                    other.location_of_node(statement),
                )

    # --- imports

    def _imports_target_module(self, file: SourceFile) -> bool:
        for node in ast.walk(file.tree):
            if isinstance(node, ast.ImportFrom) and module_imported_from(file, node) == self.target_module_name:
                return True
            if isinstance(node, ast.Import) and any(a.name == self.target_module_name for a in node.names):
                return True
        return False

    def _imports_target_class_before(self, file: SourceFile, first_use: int) -> bool:
        for statement in file.tree.body:
            if (
                isinstance(statement, ast.ImportFrom)
                and module_imported_from(file, statement) == self.target_module_name
                and file.end_offset(statement) <= first_use
                and any(a.name == self.target_class_name and a.asname is None for a in statement.names)
            ):
                return True
        return False

    def _imports_to_add(self, references: list[tuple[SourceFile, ast.Name]]) -> dict[str, ast.ImportFrom]:
        """The `from target import Target` that each file other than the target needs, by path."""
        if not self.is_cross_file:
            return {}
        reached = files_imported_by(self.workspace, self.target)
        imports: dict[str, ast.ImportFrom] = {}
        for file, receiver in references:
            if file is self.target or file.path in imports:
                continue
            first_use = min(file.start_offset(r) for f, r in references if f is file)
            if self._imports_target_class_before(file, first_use):
                continue
            if self.target_class_name in self.context.bindings.module_of_file(file.path).scope_of(file.tree).bound_names or any(
                isinstance(node, ast.Name) and node.id == self.target_class_name for node in ast.walk(file.tree)
            ):
                raise self.refuse(
                    MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                    f"{file.path} already uses the name {self.target_class_name}, so it cannot import the target by "
                    "that name.",
                    file.location_of_node(receiver),
                )
            if file.path in reached:
                raise self.refuse(
                    MoveStaticMemberCodes.IMPORT_CYCLE,
                    f"{self.target_module_name} imports, perhaps indirectly, {file.path}, which would now import it: "
                    "an import cycle.",
                    file.location_of_node(receiver),
                )
            statement = ast.parse(f"from {self.target_module_name} import {self.target_class_name}").body[0]
            imports[file.path] = statement
        return imports

    def _import_position(self, file: SourceFile) -> tuple[int, int]:
        """The index in the body the import goes before, and the offset of that statement's first line."""
        body = file.tree.body
        index = 1 if body and is_docstring(body[0]) else 0
        while (
            index < len(body)
            and isinstance(body[index], ast.ImportFrom)
            and body[index].module == "__future__"
            and body[index].level == 0
        ):
            index += 1
        if index == len(body):
            return index, len(file.text)
        if not statement_fills_its_lines(file, body[index]):
            raise self.refuse(
                MoveStaticMemberCodes.NEW_IMPORT_NEEDED, f"There is no line in {file.path} to put the new import on."
            )
        return index, lines_of_statement(file, body[index])[0]

    def _check_import_changes_are_unobservable(self, new_workspace: Workspace, imports: dict[str, ast.ImportFrom]) -> None:
        for path in imports:
            if self._imports_target_module(self.workspace.file(path)):
                continue
            reason = why_first_import_may_have_effects(new_workspace, self.target_module_name, new_workspace.file(path))
            if reason is None:
                for occurrence in sys_modules_reads(self.context):
                    reason = f"{occurrence.file} reads sys.modules, which lists the modules that have run"
                    break
            if reason is None:
                for submodule_name in self.target_module_name.split(".")[1:]:
                    for file in self.workspace.files.values():
                        if any(isinstance(n, ast.Attribute) and n.attr == submodule_name for n in ast.walk(file.tree)):
                            reason = f"{file.path} reads .{submodule_name}, which the import sets"
            if reason is not None:
                message = (
                    f"{path} would import {self.target_module_name}, which may be its first import, and {reason}."
                )
                if not self.allow_import_changes:
                    raise self.refuse(
                        MoveStaticMemberCodes.NEW_IMPORT_NEEDED,
                        message,
                        None,
                        f"To change the import anyway, which can change behavior, set the option "
                        f"{ALLOW_IMPORT_CHANGES_OPTION} (--allow-import-changes).",
                    )
                self.warnings.append(RefactoringWarning(IMPORT_CHANGE_WARNING, message))

    # --- edits

    def _edits(
        self,
        references: list[tuple[SourceFile, ast.Name]],
        imports: dict[str, ast.ImportFrom],
        target_class: ast.ClassDef | None,
    ) -> list[TextEdit]:
        workspace, source, target, member = self.workspace, self.source, self.target, self.member
        newline = newline_of(source.text)
        indentation = _body_indentation(source, self.source_class)
        if indentation.strip(" \t") or not indentation:
            raise self.refuse(
                MoveStaticMemberCodes.TARGET_NOT_USABLE, "The body of the source class does not start on its own line."
            )
        start, end = lines_of_statement(source, member)
        moved_text = source.text[start:end]
        if not moved_text.endswith(("\n", "\r")):
            moved_text += newline
        edits = []
        text_before = source.text[:start]
        removed_start, removed_end = start, end
        if member is self.source_class.body[-1]:
            previous_text = text_before.rstrip()
            removed_start = len(previous_text) + len(re.match(r"[^\n]*\n?", text_before[len(previous_text) :]).group(0))
        elif member is self.source_class.body[0] or re.search(r"(?:^|\n)[ \t]*\r?\n$", text_before):
            removed_end += re.match(r"(?:[ \t]*\r?\n)*", source.text[end:]).end()
        edits.append(workspace.edit(source.path, removed_start, removed_end, ""))
        if target_class is None:
            edits.append(workspace.edit(target.path, 0, 0, f"class {self.target_class_name}:{newline}{moved_text}"))
        else:
            if _body_indentation(target, target_class) != indentation:
                raise self.refuse(
                    MoveStaticMemberCodes.TARGET_NOT_USABLE,
                    "The two classes indent their bodies differently, or a body does not start on its own line.",
                )
            last_statement = target_class.body[-1]
            if not statement_fills_its_lines(target, last_statement):
                raise self.refuse(
                    MoveStaticMemberCodes.TARGET_NOT_USABLE, "The last statement of the target does not fill its lines."
                )
            separator = ""
            if isinstance(member, _FUNCTION_NODES):
                separator = newline_of(target.text)
            insert_at = lines_of_statement(target, last_statement)[1]
            if not target.text[:insert_at].endswith(("\n", "\r")):
                separator = newline_of(target.text) + separator
            edits.append(workspace.edit(target.path, insert_at, insert_at, separator + moved_text))
        for file, receiver in references:
            edits.append(
                workspace.edit(file.path, file.start_offset(receiver), file.end_offset(receiver), self.target_class_name)
            )
        for path, statement in imports.items():
            file = workspace.file(path)
            _, at = self._import_position(file)
            text = f"from {self.target_module_name} import {self.target_class_name}{newline_of(file.text)}"
            if at == len(file.text) and not file.text.endswith(("\n", "\r")):
                text = newline_of(file.text) + text
            edits.append(workspace.edit(path, at, at, text))
        edits.sort(key=lambda edit: (edit.file, edit.start.line, edit.start.column))
        return edits

    def _verify_new_trees(
        self,
        new_workspace: Workspace,
        references: list[tuple[SourceFile, ast.Name]],
        imports: dict[str, ast.ImportFrom],
        target_class: ast.ClassDef | None,
    ) -> None:
        """Each file is the old one with the member moved, each `Source` made the target, and the imports added."""
        copies: dict[str, tuple[ast.Module, dict[int, ast.AST]]] = {}

        def copy_of(file: SourceFile) -> tuple[ast.Module, dict[int, ast.AST]]:
            if file.path not in copies:
                tree = copy.deepcopy(file.tree)
                copies[file.path] = (tree, {id(a): b for a, b in zip(ast.walk(file.tree), ast.walk(tree))})
            return copies[file.path]

        source_tree, source_map = copy_of(self.source)
        moved = source_map[id(self.member)]
        source_map[id(self.source_class)].body.remove(moved)
        if target_class is None:
            expected_new = ast.parse(f"class {self.target_class_name}:\n    pass\n")
            expected_new.body[0].body = [moved]
            copies[self.target.path] = (expected_new, {})
        else:
            _, target_map = copy_of(self.target)
            target_map[id(target_class)].body.append(moved)
        for file, receiver in references:
            copy_of(file)[1][id(receiver)].id = self.target_class_name
        for path, statement in imports.items():
            tree = copy_of(self.workspace.file(path))[0]
            index, _ = self._import_position(self.workspace.file(path))
            tree.body.insert(index, statement)
        for path, (tree, _) in copies.items():
            if ast.dump(tree) != ast.dump(new_workspace.file(path).tree):
                raise self.refuse(RefusalCodes.INTERNAL_VERIFICATION_FAILED, f"{path} is not the expected program.")


def _request_from_options(location: Location, options: dict) -> MoveStaticMemberRequest:
    true_or_false_option(options, "widenAccessibility")
    return MoveStaticMemberRequest(
        location.file,
        location.start,
        required_name(options, "target"),
        location.selection_pattern,
        true_or_false_option(options, ALLOW_IMPORT_CHANGES_OPTION),
        true_or_false_option(options, CREATE_TARGET_OPTION),
    )


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--target", required=True, help="the class to move the member to, such as pricing.Pricing")
    command.add_argument(
        "--allow-import-changes",
        action="store_true",
        help="add imports even where that may run a module's code at another time; this can change behavior",
    )
    command.add_argument(
        "--create-target", action="store_true", help="create the target module next to the file if it does not exist"
    )


DESCRIPTOR = RefactoringDescriptor(
    name="move-static-member",
    is_experimental=False,
    help="move a @staticmethod or literal class attribute to another closed class",
    location_kind=AtCursor(),
    request_class=MoveStaticMemberRequest,
    run=move_static_member,
    request_from_options=_request_from_options,
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: MoveStaticMemberRequest(
        location.file,
        location.start,
        arguments.target,
        location.selection_pattern,
        arguments.allow_import_changes,
        arguments.create_target,
    ),
)
