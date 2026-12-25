"""Code that can get a class, the function of a method, or the names of either, without naming them where that shows.

This is an allow-list: a name with two underscores on both sides, a module of the standard library, or a use of `type`
that is not known to be harmless counts as reflection. So does whatever a later Python adds, until someone finds a
reason why it is harmless and adds it here.
"""

from __future__ import annotations

import ast
import re
import types
from collections.abc import Iterator

from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import DynamicAccess, Location
from riktigrefactor.semantics import (
    OccurrenceRole,
    Symbol,
    SymbolKind,
    is_dunder_name,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.workspace import SourceFile

_FUNCTION_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef)

_NAMES_THAT_DESCRIBE_TEXT = """
    __all__ __author__ __copyright__ __credits__ __date__ __debug__ __description__ __doc__ __email__ __file__
    __future__ __license__ __maintainer__ __module__ __name__ __package__ __path__ __qualname__ __status__ __title__
    __url__ __version__
    """
_NAMES_THAT_DESCRIBE = frozenset(_NAMES_THAT_DESCRIBE_TEXT.split())
"""Of a module or a class: text, numbers, and lists of names."""

_METHODS_THAT_GET_OBJECTS_TEXT = """
    __abs__ __add__ __aenter__ __aexit__ __aiter__ __and__ __anext__ __await__ __bool__ __bytes__ __call__ __ceil__
    __complex__ __contains__ __copy__ __deepcopy__ __del__ __delattr__ __delete__ __delitem__ __divmod__ __enter__
    __eq__ __exit__ __float__ __floor__ __floordiv__ __format__ __fspath__ __ge__ __getattr__ __getitem__ __getnewargs__
    __getnewargs_ex__ __getstate__ __gt__ __hash__ __iadd__ __iand__ __ifloordiv__ __ilshift__ __imatmul__ __imod__
    __imul__ __index__ __init__ __instancecheck__ __int__ __invert__ __ior__ __ipow__ __irshift__ __isub__ __iter__
    __itruediv__ __ixor__ __le__ __len__ __length_hint__ __lshift__ __lt__ __matmul__ __missing__ __mod__ __mul__ __ne__
    __neg__ __next__ __or__ __pos__ __post_init__ __pow__ __radd__ __rand__ __rdivmod__ __repr__ __reversed__
    __rfloordiv__ __rlshift__ __rmatmul__ __rmod__ __rmul__ __ror__ __round__ __rpow__ __rrshift__ __rshift__ __rsub__
    __rtruediv__ __rxor__ __set__ __setattr__ __setitem__ __setstate__ __sizeof__ __str__ __sub__ __truediv__ __trunc__
    __xor__
    """
_METHODS_THAT_GET_OBJECTS = frozenset(_METHODS_THAT_GET_OBJECTS_TEXT.split())
"""Python calls them with objects, and never with the class of one. `__get__`, `__set_name__`, `__subclasshook__`, and
`__subclasscheck__` get a class."""

_METHODS_THAT_GET_THEIR_OWN_CLASS = frozenset(
    ["__class_getitem__", "__init_subclass__", "__new__"]
)
"""class_families.py refuses the first two in a family, and follows the class that the third gets."""

_OTHER_HARMLESS_NAMES = frozenset(
    ["__cause__", "__context__", "__match_args__", "__slots__", "__suppress_context__", "__traceback__"]
)  # fmt: skip
"""The frames of a traceback are reached by `tb_frame`, which counts."""

HARMLESS_DUNDER_NAMES = (
    _NAMES_THAT_DESCRIBE
    | _METHODS_THAT_GET_OBJECTS
    | _METHODS_THAT_GET_THEIR_OWN_CLASS
    | _OTHER_HARMLESS_NAMES
)

_HARMLESS_STANDARD_MODULES_TEXT = """
    __future__ abc argparse array ast asyncio atexit base64 binascii bisect bz2 calendar cmath cmd codecs collections
    colorsys compression concurrent configparser contextlib contextvars copy csv curses dataclasses datetime decimal
    difflib email enum errno fcntl filecmp fileinput fnmatch fractions ftplib functools getopt getpass gettext glob
    graphlib grp gzip hashlib heapq hmac html http imaplib io ipaddress itertools json keyword linecache locale logging
    lzma mailbox math mimetypes mmap msvcrt multiprocessing netrc ntpath numbers operator optparse os pathlib platform
    plistlib poplib posixpath pprint pwd queue quopri random re readline reprlib resource sched secrets select selectors
    shlex shutil signal smtplib socket socketserver sqlite3 ssl stat statistics string stringprep struct subprocess sys
    sysconfig syslog tarfile tempfile termios textwrap threading time token tokenize tomllib traceback tty types typing
    unicodedata unittest urllib uuid warnings wave weakref webbrowser winreg winsound xml zipfile zlib zoneinfo
    """
HARMLESS_STANDARD_MODULES = frozenset(_HARMLESS_STANDARD_MODULES_TEXT.split())
"""Those that hand out no class and no function which the program did not give them, apart from the names below."""

_HARMLESS_NAMES_OF_SYS_TEXT = """
    argv base_exec_prefix base_prefix byteorder copyright exc_info exception exec_prefix executable exit flags
    float_info getdefaultencoding getfilesystemencoding getrecursionlimit getrefcount getsizeof hash_info hexversion
    implementation int_info intern is_finalizing maxsize maxunicode orig_argv path platform prefix ps1 ps2
    set_int_max_str_digits get_int_max_str_digits setrecursionlimit stderr stdin stdlib_module_names stdout
    thread_info version version_info warnoptions winver getwindowsversion builtin_module_names
    """
_HARMLESS_NAMES_OF_MODULES = {
    "sys": frozenset(_HARMLESS_NAMES_OF_SYS_TEXT.split()),
    "types": frozenset(
        ["EllipsisType", "GenericAlias", "MappingProxyType", "NoneType", "NotImplementedType", "SimpleNamespace", "UnionType"]
    ),
}  # fmt: skip
_REFLECTIVE_NAMES_OF_MODULES = {
    "abc": {"abstractclassmethod"},
    "logging": {"config"},
    "threading": {"setprofile", "setprofile_all_threads", "settrace", "settrace_all_threads"},
    "typing": {"ForwardRef", "evaluate_forward_ref", "get_type_hints"},
}  # fmt: skip
"""The rest of these modules is harmless. `get_type_hints` gives the classes that strings name."""
_REFLECTIVE_NAMES_OF_ANY_MODULE = {
    "_getframe",
    "_getframemodulename",
    "evaluate_forward_ref",
    "get_annotations",
    "get_type_hints",
    "getattr_static",
    "getmembers",
    "getmembers_static",
}
_FUNCTIONS_TAKING_AN_ATTRIBUTE_NAME = {"attrgetter", "methodcaller"}
_TYPES_WITH_INTERNALS_OF_FUNCTIONS = (
    types.AsyncGeneratorType,
    types.CodeType,
    types.CoroutineType,
    types.FrameType,
    types.GeneratorType,
    types.TracebackType,
)
_ATTRIBUTES_WITH_INTERNALS_OF_FUNCTIONS = {
    name
    for internal_type in _TYPES_WITH_INTERNALS_OF_FUNCTIONS
    for name in dir(internal_type)
    if re.match(r"(ag|co|cr|f|gi|tb)_", name)
} | {"cell_contents"}
"""Such as `f_code`, `co_consts` and `gi_frame`."""
_BUILTINS_WRITING_TEXT = {"format", "print", "repr", "str"}


def find_reflection(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[DynamicAccess, str, Location]]:
    """Each use of a name, module, or builtin that is not known to be harmless, with the option that allows it."""
    for file in context.workspace.files.values():
        docstrings = _docstrings(file.tree)
        for node in ast.walk(file.tree):
            found = _why_reflective(context, file, node, docstrings)
            if found is not None:
                location = (
                    file.location_of_node(node)
                    if hasattr(node, "lineno")
                    else file.location_of_node(context.parents.of(file, node))
                )
                yield found[0], found[1], location


def _why_reflective(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST, docstrings: set[int]
) -> tuple[DynamicAccess, str] | None:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return _why_import_is_reflective(node)
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, str) or id(node) in docstrings:
            return None
        name = _reflective_name_in_string(context, file, node)
        if name is None:
            return None
        return DynamicAccess.MATCHING_STRINGS, f"the string {node.value!r}"
    for name in _names_spelled_by(node):
        if _is_reflective_name(name):
            return DynamicAccess.GETATTR, f"the use of {name}"
    if isinstance(node, (ast.Name, ast.Attribute)):
        return (
            _why_use_of_module_is_reflective(context, file, node)
            or _why_attribute_name_is_computed(context, file, node)
            or _why_use_of_builtin_is_reflective(context, file, node)
        )
    return None


def _docstrings(tree: ast.Module) -> set[int]:
    return {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, *_FUNCTION_DEFINITIONS))
        and node.body
        and isinstance(node.body[0], ast.Expr)
    }


def _is_reflective_name(name: str) -> bool:
    return (
        (is_dunder_name(name) and name not in HARMLESS_DUNDER_NAMES)
        or name in _REFLECTIVE_NAMES_OF_ANY_MODULE
        or name in _ATTRIBUTES_WITH_INTERNALS_OF_FUNCTIONS
    )


def _names_spelled_by(node: ast.AST) -> list[str]:
    """Every identifier that the node itself has, whatever kind of node it is."""
    names = []
    for field, value in ast.iter_fields(node):
        if field in ("id", "attr", "name", "arg", "asname", "rest") and isinstance(
            value, str
        ):
            names.append(value)
        elif field in ("kwd_attrs", "names") and isinstance(value, list):
            names.extend(name for name in value if isinstance(name, str))
    return names


def _reflective_name_in_string(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Constant
) -> str | None:
    """`"0.__class__"` for a formatter, or `"f_code"` for `getattr`; not the usual `__name__ == "__main__"`."""
    if node.value == "__main__":
        parent = context.parents.of(file, node)
        if isinstance(parent, ast.Compare) and any(
            isinstance(side, ast.Name) and side.id == "__name__"
            for side in (parent.left, *parent.comparators)
        ):
            return None
    dunder_names = re.findall(r"__\w+?__(?!\w)", node.value)
    attributes = re.split(r"[.:]", node.value)
    return next(
        (name for name in (*dunder_names, *attributes) if _is_reflective_name(name)),
        None,
    )


# ---- modules ----


def _why_import_is_reflective(
    node: ast.Import | ast.ImportFrom,
) -> tuple[DynamicAccess, str] | None:
    if isinstance(node, ast.Import):
        found = next(
            (a.name for a in node.names if _is_reflective_module(a.name)), None
        )
    elif node.level:
        found = None
    else:
        module = node.module or ""
        found = module if _is_reflective_module(module) else None
        for alias in node.names:
            is_whole_module = alias.name == "*" and (
                module in _HARMLESS_NAMES_OF_MODULES
                or module in _REFLECTIVE_NAMES_OF_MODULES
            )
            if is_whole_module or _is_reflective_member(module, alias.name):
                found = f"{module}.{alias.name}"
    if found is None:
        return None
    return DynamicAccess.IMPORT_MODULE, f"the import of {found}"


def _is_reflective_module(name: str) -> bool:
    top, _, rest = name.partition(".")
    if top != "__main__" and top not in STANDARD_LIBRARY_MODULES:
        return False
    return top not in HARMLESS_STANDARD_MODULES or rest.partition(".")[
        0
    ] in _REFLECTIVE_NAMES_OF_MODULES.get(top, ())


def _is_reflective_member(module: str, name: str) -> bool:
    if module in _HARMLESS_NAMES_OF_MODULES:
        return name not in _HARMLESS_NAMES_OF_MODULES[module]
    if name in _REFLECTIVE_NAMES_OF_MODULES.get(module, ()):
        return True
    if module.partition(".")[0] not in STANDARD_LIBRARY_MODULES:
        return False
    if name.startswith("_") and not is_dunder_name(name):
        return True
    member = standard_object(Symbol(SymbolKind.EXTERNAL, module, (), name))
    return isinstance(member, types.ModuleType) and _is_reflective_module(
        member.__name__
    )


def _why_use_of_module_is_reflective(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Name | ast.Attribute
) -> tuple[DynamicAccess, str] | None:
    module = _standard_module_named_by(context, file, node)
    if module is not None:
        parent = context.parents.of(file, node)
        has_reflective_members = (
            module in _HARMLESS_NAMES_OF_MODULES
            or module in _REFLECTIVE_NAMES_OF_MODULES
        )
        if has_reflective_members and not isinstance(parent, ast.Attribute):
            return DynamicAccess.IMPORT_MODULE, f"the module {module} used as a value"
    if isinstance(node, ast.Attribute):
        module = _standard_module_named_by(context, file, node.value)
        if module is not None and _is_reflective_member(module, node.attr):
            return DynamicAccess.IMPORT_MODULE, f"the use of {module}.{node.attr}"
    return None


def _standard_module_named_by(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> str | None:
    """Also when the name may be something else, as after `try: import x`, `except ImportError: x = None`."""
    if not isinstance(node, (ast.Name, ast.Attribute)):
        return None
    symbols = {
        *context.bindings.meanings.of_expression(file, node).possible,
        origin_of_expression(context, file, node),
    }
    for symbol in symbols:
        if symbol is None or symbol.kind is not SymbolKind.EXTERNAL:
            continue
        if not symbol.name:
            if symbol.module.partition(".")[0] in STANDARD_LIBRARY_MODULES:
                return symbol.module
            continue
        found = standard_object(symbol)
        if isinstance(found, types.ModuleType):
            return found.__name__
    return None


def is_standard_module(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> bool:
    """Whether the expression is certainly a module of the standard library, such as `os.path`."""
    origin = origin_of_expression(context, file, node)
    if (
        origin is None
        or origin.kind is not SymbolKind.EXTERNAL
        or origin.module.partition(".")[0] not in STANDARD_LIBRARY_MODULES
    ):
        return False
    if not origin.name:
        return True
    name = origin.name.rpartition(".")[2]
    return isinstance(
        standard_object(origin), types.ModuleType
    ) and not _may_set_attribute(context, name)


def _may_set_attribute(context: AnalyzedWorkspace, name: str) -> bool:
    if any(
        o.symbol.name == name
        and o.role in (OccurrenceRole.ATTRIBUTE_WRITE, OccurrenceRole.ATTRIBUTE_DELETE)
        for o in context.bindings.occurrences
    ):
        return True
    spelled = set()
    is_in_a_string = False
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            spelled.update(_names_spelled_by(node))
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                is_in_a_string |= node.value.rpartition(".")[2] == name
    return is_in_a_string and not spelled.isdisjoint({"setattr", "delattr", "patch"})


def _why_attribute_name_is_computed(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Name | ast.Attribute
) -> tuple[DynamicAccess, str] | None:
    """`attrgetter(name)`, which looks up a name that the source does not show."""
    origin = origin_of_expression(context, file, node)
    spelled = {getattr(node, "id", None), getattr(node, "attr", None)}
    if origin is not None:
        spelled.add(origin.name)
    functions = spelled & _FUNCTIONS_TAKING_AN_ATTRIBUTE_NAME
    if not functions:
        return None
    call = context.parents.of(file, node)
    if isinstance(call, ast.Call) and call.func is node:
        names = call.args[:1] if "methodcaller" in functions else call.args
        if names and all(isinstance(name, ast.Constant) for name in names):
            return None
    return (
        DynamicAccess.GETATTR,
        f"a use of {min(functions)} with a name that is not a literal",
    )


# ---- builtins ----


def _why_use_of_builtin_is_reflective(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Name | ast.Attribute
) -> tuple[DynamicAccess, str] | None:
    if not isinstance(node, ast.Name) or not any(
        o.symbol.kind is SymbolKind.BUILTIN and o.role is OccurrenceRole.READ
        for o in context.bindings.module_of_file(file.path).occurrences_of_node(node)
    ):
        return None
    if node.id == "dir":
        return DynamicAccess.NAMESPACE_DICT, "a use of dir"
    if node.id == "locals":
        return DynamicAccess.LOCALS, "a use of locals"
    if node.id == "type" and not _only_describes_a_type(context, file, node):
        return DynamicAccess.GETATTR, "a use of type"
    if node.id == "classmethod" and not _decorates_a_method(context, file, node):
        return DynamicAccess.GETATTR, "a use of classmethod other than on a method"
    return None


def _decorates_a_method(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> bool:
    function = context.parents.of(file, name)
    return (
        isinstance(function, _FUNCTION_DEFINITIONS)
        and name in function.decorator_list
        and isinstance(context.parents.of(file, function), ast.ClassDef)
    )


def _only_describes_a_type(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> bool:
    """`type(x).__name__`, `type(x) is Order`, `print(type(x))`, and `isinstance(x, type)`, but not
    `type(x).show(other)`, or `type(x) == other`, which gives the class to the other object's `__eq__`.
    """
    call = context.parents.of(file, name)
    if not isinstance(call, ast.Call):
        return False
    if call.func is not name:
        return call.args[-1:] == [name] and _is_call_of_builtin(
            context, file, call, {"isinstance", "issubclass"}
        )
    if len(call.args) != 1 or call.keywords:
        return False
    use = context.parents.of(file, call)
    if isinstance(use, ast.Attribute):
        return use.attr in _NAMES_THAT_DESCRIBE and isinstance(use.ctx, ast.Load)
    if isinstance(use, ast.Compare):
        return all(isinstance(o, (ast.Is, ast.IsNot)) for o in use.ops) or (
            all(isinstance(o, (ast.Eq, ast.NotEq)) for o in use.ops)
            and all(
                isinstance(side, ast.Call)
                and len(side.args) == 1
                and _is_call_of_builtin(context, file, side, {"type"})
                for side in (use.left, *use.comparators)
            )
        )
    if isinstance(use, ast.Call):
        return call in use.args and _is_call_of_builtin(
            context, file, use, _BUILTINS_WRITING_TEXT
        )
    return isinstance(use, (ast.FormattedValue, ast.Expr))


def _is_call_of_builtin(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call, names: set[str]
) -> bool:
    origin = origin_of_expression(context, file, call.func)
    return (
        origin is not None
        and origin.kind is SymbolKind.BUILTIN
        and origin.name in names
    )


def imports_other_packages(context: AnalyzedWorkspace) -> bool:
    """Whether a file imports something that is neither of the workspace nor of the standard library, apart from pytest."""
    known = {"pytest", *STANDARD_LIBRARY_MODULES}
    known.update(name.partition(".")[0] for name in context.workspace.modules)
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                imported = [node.module or ""]
            else:
                continue
            if any(name.partition(".")[0] not in known for name in imported):
                return True
    return False
