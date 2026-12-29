"""No new code may recognize a dangerous function by how it is spelled, since a program can name it otherwise."""

from __future__ import annotations

import ast
from pathlib import Path

import riktigrefactor

PACKAGE = Path(riktigrefactor.__file__).parent

# Each name is reported as the key of its row, so that a place that handles a family is one entry.
FAMILIES = {
    "getattr": ["getattr", "setattr", "delattr", "hasattr"],
    "vars": ["vars", "globals", "locals", "dir"],
    "eval": ["eval", "exec", "compile"],
    "_getframe": ["_getframe", "currentframe", "stack", "extract_stack"],
    "getmembers": ["getmembers", "getmembers_static"],
    "attrgetter": ["attrgetter", "methodcaller"],
    "timeit": ["timeit", "repeat", "Timer"],
    "logging": ["basicConfig", "Formatter", "warning"],
    "unittest.main": ["main", "TestProgram"],
}
OTHER_NAMES = [
    "addsitedir",
    "classmethod",
    "create_autospec",
    "dataclass",
    "fixture",
    "get_annotations",
    "get_type_hints",
    "getclosurevars",
    "getfullargspec",
    "help",
    "import_module",
    "patch",
    "signature",
    "singledispatch",
    "singledispatchmethod",
    "staticmethod",
]
REPORTED_AS = {name: family for family, names in FAMILIES.items() for name in names}
REPORTED_AS.update({name: name for name in OTHER_NAMES})

# Functions that return how a node is spelled.
SPELLING_FUNCTIONS = {
    "_last_name",
    "_names_spelled_by",
    "attribute_names_spelled_by",
    "spelled_in",
}

# The places that there are. This list may only shrink.
BASELINE = """
annotation_readers AnnotationReaders._code_that_lists_a_class dataclass
annotation_readers AnnotationReaders._code_that_lists_a_class vars
annotation_readers AnnotationReaders._inspect_may_read _getframe
annotation_readers AnnotationReaders._why_it_reads _getframe
annotation_readers AnnotationReaders._why_it_reads create_autospec
annotation_readers AnnotationReaders._why_it_reads get_annotations
annotation_readers AnnotationReaders._why_it_reads get_type_hints
annotation_readers AnnotationReaders._why_it_reads getfullargspec
annotation_readers AnnotationReaders._why_it_reads help
attribute_reads _objects_whose_attributes_it_sets getattr
attribute_reads _objects_whose_attributes_it_sets vars
attribute_reads dictionary_that_is_kept getattr
attribute_reads dictionary_that_is_kept vars
computed_format_strings _makes_an_unknown_log_format logging
dunder_all DunderAllElsewhere._modules_reached_by_string getattr
dunder_all DunderAllElsewhere._modules_reached_by_string vars
dynamic_access _cannot_be_a_module staticmethod
dynamic_access _dynamic_builtin_reads eval
dynamic_access _dynamic_builtin_reads vars
dynamic_access _find_name_strings_given_to_the_runtime getattr
dynamic_access _find_name_strings_given_to_the_runtime getmembers
dynamic_access _find_name_strings_given_to_the_runtime vars
dynamic_access _find_replacements_of_module getattr
dynamic_access _find_replacements_of_module patch
dynamic_access _may_be_a_namespace_giving getmembers
dynamic_access _may_be_a_namespace_giving vars
dynamic_access _reads_of_computed_members getattr
dynamic_access find_uses_of_the_spelling_outside_the_binding_model attrgetter
extract_iife Extraction.check_class_namespace eval
extract_iife Extraction.check_class_namespace vars
extract_iife Extraction.handlers_end_the_function_unobserved eval
extract_iife Extraction.handlers_end_the_function_unobserved vars
extract_iife Extraction.scan_structure eval
extract_iife Extraction.scan_structure vars
field_annotations _Evaluation._is_given_by_its_decorators dataclass
function_uses _is_inspect_signature signature
inline_function _check_body _getframe
inline_function _check_body eval
inline_function _check_body vars
instance_attributes find_dynamic_attribute_access eval
instance_attributes find_dynamic_attribute_access getattr
instance_attributes find_dynamic_attribute_access vars
introduce_parameter _IntroduceParameter._check_part _getframe
introduce_parameter _IntroduceParameter._check_part eval
introduce_parameter _IntroduceParameter._check_part vars
introduce_parameter _IntroduceParameter._only_says_how_it_is_bound classmethod
introduce_parameter _IntroduceParameter._only_says_how_it_is_bound staticmethod
introduce_parameter _IntroduceParameter._reports_the_frame_it_runs_in logging
module_import_effects may_read_attribute attrgetter
module_import_effects may_read_attribute getattr
move_static_member _Move._check_member_can_move staticmethod
move_to_module _Move._check_body logging
names_given_to_test_cases _names_given unittest.main
names_in_strings _find_strings_run_as_code eval
names_in_strings _find_strings_run_as_code timeit
names_set_by_spelling _modules_whose_namespace_it_is vars
names_set_by_spelling _spells_what_it_sets eval
names_set_by_spelling modules_set_by_computed_names getattr
names_set_from_outside _gives_a_computed_name getattr
names_set_from_outside _is_call_that_leaves_attribute_alone getattr
names_set_from_outside _is_call_that_leaves_attribute_alone vars
names_set_from_outside _sets_a_computed_name getattr
objects_given_to_libraries _Search.follow_argument getattr
objects_given_to_libraries _Search.is_taken_by_a_method logging
objects_given_to_libraries _is_re_compile eval
objects_given_to_libraries _is_static staticmethod
possible_changes _Middle._is_a_harmless_call logging
possible_changes _changes_something getattr
reflection _why_attribute_name_is_computed attrgetter
reflection _why_attribute_of_a_library_is_reflective vars
reflection _why_patch_replaces_what_is_trusted getattr
reflection _why_patch_replaces_what_is_trusted patch
reflection _why_use_of_builtin_is_reflective classmethod
reflection _why_use_of_builtin_is_reflective vars
reflection attribute_names_in_call attrgetter
reflection attribute_names_in_call getattr
reflection decorates_for_pytest fixture
remove_unused_import _is_call_of_import_module import_module
rename _is_only_called_by_its_own_name getattr
repeated_truth_tests _is_builtin_that_gives_a_bool getattr
replace_duplicate_function _check_equivalent logging
semantics _WorkspaceAnalyzer._dynamic_uses_from_occurrences eval
semantics _WorkspaceAnalyzer._dynamic_uses_from_occurrences getattr
semantics _WorkspaceAnalyzer._dynamic_uses_from_occurrences vars
semantics _WorkspaceAnalyzer._note_attribute_rebinding _getframe
semantics _WorkspaceAnalyzer._note_attribute_rebinding import_module
semantics _WorkspaceAnalyzer._note_name_rebinding eval
semantics _WorkspaceAnalyzer._note_name_rebinding import_module
semantics _WorkspaceAnalyzer._note_name_rebinding vars
source_files imports_of import_module
type_hints TypeHints._find_names_set_by_spelling getattr
type_hints TypeHints._find_names_set_by_spelling patch
"""

ADVICE = """
New code compares how something is spelled with the name of a function: {places}
A program can name that function otherwise, such as `from builtins import getattr as other`.
Ask name_meanings.py what the node certainly is, or may be, instead.
"""
GONE = """
These entries of BASELINE are no longer found: {places}
Delete them, so that the places stay gone.
"""


class _Package:
    def __init__(self, directory) -> None:
        self.trees = {
            path.stem: ast.parse(path.read_bytes())
            for path in sorted(directory.glob("*.py"))
        }

    def places(self):
        """Each (module, function, name) where a spelling is compared with a dangerous name."""
        found = set()
        for module, tree in self.trees.items():
            for function, spellings, node in _nodes_by_function(tree):
                for spelled, constant in _comparisons(node):
                    if _is_spelling(spelled, spellings):
                        for name in self._strings_of(module, constant):
                            if name in REPORTED_AS:
                                found.add((module, function, REPORTED_AS[name]))
        return found

    def _strings_of(self, module, node, followed=frozenset()):
        """The strings that the expression holds, also through module-level constants."""
        if type(node).__name__ == "Str":  # before Python 3.8
            return {node.s}
        if type(node).__name__ == "Constant" and isinstance(node.value, str):
            return {node.value}
        if isinstance(node, ast.Name):
            return self._strings_of_constant(module, node.id, followed)
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id in self.trees:
                return self._strings_of_constant(node.value.id, node.attr, followed)
            return set()
        if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
            parts = node.elts
        elif isinstance(node, ast.Dict):
            parts = [key for key in node.keys if key is not None]
        elif isinstance(node, ast.BinOp):
            parts = [node.left, node.right]
        elif isinstance(node, ast.Starred):
            parts = [node.value]
        elif isinstance(node, ast.Call):
            parts = node.args
        else:
            parts = []
        return set().union(
            *(self._strings_of(module, part, followed) for part in parts)
        )

    def _strings_of_constant(self, module, name, followed):
        if (module, name) in followed:
            return set()
        followed = followed | {(module, name)}
        found = set()
        for statement in self.trees[module].body:
            if isinstance(statement, (ast.Assign, ast.AnnAssign)):
                if statement.value is not None and name in _assigned_names(statement):
                    found |= self._strings_of(module, statement.value, followed)
            elif isinstance(statement, ast.ImportFrom):
                package, _, source = (statement.module or "").partition(".")
                if package == "riktigrefactor" and source in self.trees:
                    for alias in statement.names:
                        if (alias.asname or alias.name) == name:
                            found |= self._strings_of_constant(
                                source, alias.name, followed
                            )
        return found


def _assigned_names(assignment):
    targets = getattr(assignment, "targets", None) or [assignment.target]
    return [target.id for target in targets if isinstance(target, ast.Name)]


def _nodes_by_function(node, function="", spellings=frozenset()):
    """Each node, with the dotted name of what holds it and the variables there that hold a spelling."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = (function + "." + child.name).lstrip(".")
            yield from _nodes_by_function(child, name, _variables_with_spellings(child))
        else:
            yield function, spellings, child
            yield from _nodes_by_function(child, function, spellings)


def _variables_with_spellings(function):
    variables = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and _is_spelling(node.value, variables):
            variables.update(_assigned_names(node))
    return frozenset(variables)


def _is_spelling(node, variables):
    """Whether the expression is how some node is spelled."""
    if isinstance(node, ast.Attribute):
        return node.attr in ("id", "attr", "name")
    if isinstance(node, ast.Name):
        return node.id in variables
    if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
        return any(_is_spelling(element, variables) for element in node.elts)
    if not isinstance(node, ast.Call):
        return False
    called = getattr(node.func, "id", getattr(node.func, "attr", None))
    if called == "getattr" and len(node.args) > 1:
        attribute = node.args[1]
        value = getattr(attribute, "value", getattr(attribute, "s", None))
        return value in ("id", "attr", "name")
    return called in SPELLING_FUNCTIONS


def _comparisons(node):
    """The pairs of expressions that the node compares, in both orders."""
    pairs = []
    if isinstance(node, ast.Compare):
        operands = [node.left, *node.comparators]
        for operator, left, right in zip(node.ops, operands, operands[1:]):
            if isinstance(operator, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)):
                pairs.append((left, right))
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitAnd):
        pairs.append((node.left, node.right))
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        methods = ("isdisjoint", "intersection", "issubset", "issuperset", "get")
        if node.func.attr in methods and node.args:
            pairs.append((node.func.value, node.args[0]))
    return pairs + [(right, left) for left, right in pairs]


def _listed(places):
    return "".join("\n" + " ".join(place) for place in sorted(places))


def test_dangerous_functions_are_not_recognized_in_new_places_by_their_spelling():
    baseline = {tuple(line.split()) for line in BASELINE.strip().splitlines()}
    found = _Package(PACKAGE).places()

    assert not found - baseline, ADVICE.format(places=_listed(found - baseline))
    assert not baseline - found, GONE.format(places=_listed(baseline - found))
