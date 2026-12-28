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
from riktigrefactor.closed_classes import class_whose_self_is
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.modules_without_reflection import (
    HARMLESS_MODULES,
    HARMLESS_NAMES_OF_MODULES,
    TYPES_THAT_ARE_HARMLESS_IN_A_TEST,
)
from riktigrefactor.protocol import DynamicAccess, Location
from riktigrefactor.semantics import (
    OccurrenceRole,
    Symbol,
    SymbolKind,
    is_dunder_name,
)
from riktigrefactor.source_files import without_suffix
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.strings_as_types import is_in_a_type_hint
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
HARMLESS_STANDARD_MODULES = frozenset(
    [*_HARMLESS_STANDARD_MODULES_TEXT.split(), *HARMLESS_MODULES]
)
"""Those that hand out no class and no function which the program did not give them, apart from the names below."""

_HARMLESS_NAMES_OF_SYS_TEXT = """
    argv base_exec_prefix base_prefix byteorder copyright exc_info exception exec_prefix executable exit flags
    float_info getdefaultencoding getfilesystemencoding getrecursionlimit getrefcount getsizeof hash_info hexversion
    implementation int_info intern is_finalizing maxsize maxunicode orig_argv path platform prefix ps1 ps2
    set_int_max_str_digits get_int_max_str_digits setrecursionlimit stderr stdin stdlib_module_names stdout
    thread_info version version_info warnoptions winver getwindowsversion builtin_module_names
    """
_HARMLESS_NAMES_OF_TYPES_TEXT = """
    AsyncGeneratorType BuiltinFunctionType BuiltinMethodType CoroutineType EllipsisType FrameType GeneratorType
    GenericAlias MappingProxyType ModuleType NoneType NotImplementedType SimpleNamespace TracebackType UnionType
    """
"""An object of one of these is as harmless as where it comes from; the attributes that lead to code count by name."""
_HARMLESS_NAMES_OF_MODULES = {
    "sys": frozenset(_HARMLESS_NAMES_OF_SYS_TEXT.split()),
    "types": frozenset(_HARMLESS_NAMES_OF_TYPES_TEXT.split()),
    **{
        module: frozenset(names.split())
        for module, names in HARMLESS_NAMES_OF_MODULES.items()
    },
}
_REFLECTIVE_NAMES_OF_MODULES = {
    "abc": {"abstractclassmethod"},
    "logging": {"StrFormatStyle", "config"},
    "threading": {"setprofile", "setprofile_all_threads", "settrace", "settrace_all_threads"},
    "xmlrpc": {"server"},
    "typing": {"ForwardRef", "evaluate_forward_ref", "get_protocol_members", "get_type_hints"},
}  # fmt: skip
"""The rest of these modules is harmless. `get_type_hints` gives the classes that strings name."""
_REFLECTIVE_NAMES_OF_ANY_MODULE = {
    "_func_ref",
    "get_objects",
    "get_referents",
    "get_referrers",
    "import_module",
    "resolve_name",
    "run_module",
    "run_path",
    "setprofile",
    "settrace",
    "_getframe",
    "_getframemodulename",
    "evaluate_forward_ref",
    "get_annotations",
    "get_type_hints",
    "getattr_static",
    "getmembers",
    "getmembers_static",
}
_MODULES_THAT_LIBRARIES_HOLD = {"builtins", "gc", "importlib", "inspect", "pickle", "pkgutil", "runpy", "sys"}  # fmt: skip
"""As an attribute of anything but a module, such as `PurePath().parser.sys`, which leads to every class."""
_PRIVATE_NAMES_THAT_ARE_DOCUMENTED = {
    "_asdict",
    "_field_defaults",
    "_fields",
    "_generate_next_value_",
    "_make",
    "_missing_",
    "_name_",
    "_replace",
    "_value_",
}
_NAMES_BY_WHICH_PYTEST_GIVES_CODE = {
    "cls",
    "frame",
    "func",
    "function",
    "getparent",
    "instance",
    "listchain",
    "locals",
    "module",
    "obj",
}
"""Of `request`, `metafunc`, an item, a fixture definition, or an entry of a traceback."""
_OPTIONS_OF_EVALUATE = {"globals", "locals", "owner", "type_params", None}
"""Of `ForwardRef.evaluate`, which evaluates a string; None is for `**options`."""
_MODULES_WHOSE_FUNCTIONS_ARE_TRUSTED = {
    "abc",
    "builtins",
    "collections",
    "contextlib",
    "copy",
    "dataclasses",
    "enum",
    "functools",
    "typing",
    *HARMLESS_NAMES_OF_MODULES,
}
"""What a call of their functions gives or does is known. Of any other module, only what its classes are is trusted."""
_BUILTINS_WHOSE_RESULT_IS_NOT_TRUSTED = {"builtins.input", "builtins.open"}
_FUNCTIONS_THAT_PATCH = {"multiple", "patch", "setattr"}
_WORDS_OF_PATCHING = {"MockerFixture", "mock", "mocker", "monkeypatch"}

_FUNCTIONS_TAKING_AN_ATTRIBUTE_NAME = {"attrgetter", "methodcaller"}
_BUILTINS_TAKING_AN_ATTRIBUTE_NAME = {"delattr", "getattr", "hasattr", "setattr"}
_TYPES_WITH_INTERNALS_OF_FUNCTIONS = (
    getattr(types, "AsyncGeneratorType", types.GeneratorType),  # new in Python 3.6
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
    context: AnalyzedWorkspace, *, trusts_type_hints: bool = False
) -> Iterator[tuple[DynamicAccess, str, Location]]:
    """Each use of a name, module, or builtin that is not known to be harmless, with the option that allows it.

    With `trusts_type_hints`, `type` in an annotation such as `type[Order]` is harmless.
    """
    private_names = _private_names_of_the_workspace(context)
    may_run_in_pytest = _may_run_in_pytest(context)
    attributes_giving_hinted_classes = _attributes_giving_hinted_classes(context)
    for file in context.workspace.files.values():
        docstrings = docstrings_in(file.tree)
        for node in ast.walk(file.tree):
            if (
                trusts_type_hints
                and isinstance(node, ast.Name)
                and node.id == "type"
                and is_in_a_type_hint(context, file, node)
            ):
                continue
            found = _why_reflective(context, file, node, docstrings)
            if (
                found is None
                and trusts_type_hints
                and isinstance(node, ast.Attribute)
                and node.attr in attributes_giving_hinted_classes
            ):
                found = (
                    DynamicAccess.GETATTR,
                    f"the use of .{node.attr}, which may give a class that a type hint names,",
                )
            if found is None and isinstance(node, ast.Attribute):
                found = _why_attribute_of_a_library_is_reflective(
                    context, file, node, private_names, may_run_in_pytest
                )
            if found is not None:
                location = (
                    file.location_of_node(node)
                    if hasattr(node, "lineno")
                    else file.location_of_node(context.parents.of(file, node))
                )
                yield found[0], found[1], location


def _attributes_giving_hinted_classes(context: AnalyzedWorkspace) -> set[str]:
    """`show.registry` of `functools.singledispatch`, `field.type` of a dataclass, and `parameter.annotation` of
    `inspect.signature`, where the workspace uses those.
    """
    words = {
        word
        for file in context.workspace.files.values()
        for word in re.findall(r"\w+", file.text)
    }
    found = set()
    if words & {"singledispatch", "singledispatchmethod"}:
        found |= {"dispatch", "registry"}
    if {"dataclasses", "fields"} <= words:
        found.add("type")
    if words & {"Parameter", "Signature", "signature"}:
        found |= {"annotation", "return_annotation"}
    return found


def _why_reflective(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST, docstrings: set[int]
) -> tuple[DynamicAccess, str] | None:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return _why_import_is_reflective(context, node)
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, str) or id(node) in docstrings:
            return None
        name = _reflective_name_in_string(context, file, node)
        if name is None:
            return None
        return DynamicAccess.MATCHING_STRINGS, f"the string {node.value!r}"
    for name in _names_spelled_by(node):
        if name == "__class__" and describes_a_class(context, file, node):
            continue
        if name == "pytest_pycollect_makeitem":
            return DynamicAccess.GETATTR, f"the hook {name}, which gets classes,"
        if _is_reflective_name(name):
            return DynamicAccess.GETATTR, f"the use of {name}"
    if isinstance(node, ast.Call):
        return _why_patch_replaces_what_is_trusted(context, file, node)
    if isinstance(node, (ast.Name, ast.Attribute)):
        return (
            _why_patch_is_a_value(context, file, node)
            or _why_use_of_module_is_reflective(context, file, node)
            or _why_attribute_name_is_computed(context, file, node)
            or _why_use_of_builtin_is_reflective(context, file, node)
        )
    return None


def describes_a_class(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    """`x.__class__.__name__`"""
    use = context.parents.of(file, node)
    return (
        isinstance(node, ast.Attribute)
        and isinstance(use, ast.Attribute)
        and use.attr in _NAMES_THAT_DESCRIBE
        and isinstance(use.ctx, ast.Load)
    )


def docstrings_in(tree: ast.Module) -> set[int]:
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
    known = _private_names_of_the_workspace(context)
    for name in attribute_names_in_call(context.parents.of(file, node)):
        if name in attributes and _is_private_name_of_a_library(name, known):
            return name
    return next(
        (name for name in (*dunder_names, *attributes) if _is_reflective_name(name)),
        None,
    )


def attribute_names_in_call(node: ast.AST | None) -> set[str]:
    """The names in the strings that `getattr(x, "name")` or `attrgetter("a.name")` gets."""
    if not isinstance(node, ast.Call):
        return set()
    function = {getattr(node.func, "id", None), getattr(node.func, "attr", None)}
    if not function & (
        _BUILTINS_TAKING_AN_ATTRIBUTE_NAME | _FUNCTIONS_TAKING_AN_ATTRIBUTE_NAME
    ):
        return set()
    return {
        name
        for argument in node.args
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
        for name in argument.value.split(".")
    }


# ---- attributes of objects of libraries ----


def _private_names_of_the_workspace(context: AnalyzedWorkspace) -> frozenset[str]:
    key = "private-names-of-the-workspace"
    if key not in context.cache:
        names = {
            name
            for module in context.bindings.modules.values()
            for scope in module.scopes
            for name in scope.bound_names
        }
        names.update(
            o.symbol.name
            for o in context.bindings.occurrences
            if o.role is OccurrenceRole.ATTRIBUTE_WRITE
        )
        context.cache[key] = frozenset(n for n in names if n.startswith("_"))
    return context.cache[key]


def _is_private_name_of_a_library(name: str, private_names: frozenset[str]) -> bool:
    return (
        name.startswith("_")
        and not is_dunder_name(name)
        and name not in private_names
        and name not in _PRIVATE_NAMES_THAT_ARE_DOCUMENTED
    )


def _may_run_in_pytest(context: AnalyzedWorkspace) -> bool:
    for file in context.workspace.files.values():
        if file.path.rpartition("/")[2] == "conftest.py":
            return True
        for node in ast.walk(file.tree):
            modules = _modules_imported_by(node)
            if any(m.partition(".")[0] in ("_pytest", "pytest") for m in modules):
                return True
            if isinstance(node, ast.arg) and node.arg == "request":
                return True
            if isinstance(node, _FUNCTION_DEFINITIONS) and node.name.startswith(
                "pytest_"
            ):
                return True
    return False


def _modules_imported_by(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and not node.level:
        return [node.module or ""]
    return []


def _why_attribute_of_a_library_is_reflective(
    context: AnalyzedWorkspace,
    file: SourceFile,
    node: ast.Attribute,
    private_names: frozenset[str],
    may_run_in_pytest: bool,
) -> tuple[DynamicAccess, str] | None:
    """The object is not known, so its attributes are judged by their names."""
    [occurrence] = context.bindings.module_of_file(file.path).occurrences_of_node(node)
    if occurrence.symbol.kind is not SymbolKind.ATTRIBUTE:
        return None
    description = f"the use of .{node.attr}"
    if _is_private_name_of_a_library(occurrence.symbol.name, private_names):
        return (
            DynamicAccess.GETATTR,
            f"{description}, which no code of the workspace defines,",
        )
    if node.attr in _MODULES_THAT_LIBRARIES_HOLD:
        return DynamicAccess.IMPORT_MODULE, description
    if node.attr == "evaluate":
        call = context.parents.of(file, node)
        if isinstance(call, ast.Call) and any(
            keyword.arg in _OPTIONS_OF_EVALUATE for keyword in call.keywords
        ):
            return DynamicAccess.EVAL, description
    if (
        may_run_in_pytest
        and node.attr in _NAMES_BY_WHICH_PYTEST_GIVES_CODE
        and not _is_attribute_of_own_object(context, file, node)
    ):
        return DynamicAccess.GETATTR, f"{description}, which pytest may give,"
    return None


def _is_attribute_of_own_object(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Attribute
) -> bool:
    """`self.module` in a class without a base class."""
    if not isinstance(node.value, ast.Name):
        return False
    class_node = class_whose_self_is(context, file, node.value)
    return class_node is not None and not class_node.bases


# ---- modules ----


def _why_import_is_reflective(
    context: AnalyzedWorkspace, node: ast.Import | ast.ImportFrom
) -> tuple[DynamicAccess, str] | None:
    for module in _modules_imported_by(node):
        if _may_be_a_file_of_the_workspace(context, module):
            return (
                DynamicAccess.IMPORT_MODULE,
                f"the import of {module}, which may be a file of the workspace,",
            )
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


def decorates_for_pytest(
    context: AnalyzedWorkspace, file: SourceFile, decorator: ast.expr
) -> bool:
    """`@pytest.fixture` and `@pytest.mark.slow`, also called with options: pytest calls the method on an object of its
    class.
    """
    if isinstance(decorator, ast.Call):
        decorator = decorator.func
    origin = origin_of_expression(context, file, decorator)
    return (
        origin is not None
        and origin.kind is SymbolKind.EXTERNAL
        and origin.module == "pytest"
        and (origin.name == "fixture" or origin.name.startswith("mark."))
        and "pytest" not in _parts_of_paths(context)
        and not _may_set_attribute(context, origin.name.rpartition(".")[2])
    )


def _parts_of_paths(context: AnalyzedWorkspace) -> set[str]:
    return {
        part
        for path in context.workspace.files
        for part in without_suffix(path).split("/")
    }


def is_a_file_of_the_workspace_too(context: AnalyzedWorkspace, origin: Symbol) -> bool:
    return origin.kind is SymbolKind.EXTERNAL and _may_be_a_file_of_the_workspace(
        context, origin.module
    )


def _may_be_a_file_of_the_workspace(context: AnalyzedWorkspace, module: str) -> bool:
    """A file or directory with the name of a standard module hides it where the import path leads to it first, as after
    `sys.path.insert(0, "lib")`, or for a script beside it. One at the root is what the import means.
    """
    top = module.partition(".")[0]
    if top not in STANDARD_LIBRARY_MODULES or top in context.workspace.modules:
        return False
    return top in _parts_of_paths(context)


def _is_reflective_module(name: str) -> bool:
    if name in _HARMLESS_NAMES_OF_MODULES:
        return False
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
        if not isinstance(parent, ast.Attribute) and isinstance(node.ctx, ast.Load):
            return DynamicAccess.IMPORT_MODULE, f"the module {module} used as a value"
    if isinstance(node, ast.Attribute):
        module = _standard_module_named_by(context, file, node.value)
        if (
            module is not None
            and not isinstance(node.ctx, ast.Load)
            and _is_trusted_member(module, node.attr)
        ):
            return DynamicAccess.IMPORT_MODULE, f"the change of {module}.{node.attr}"
        if (
            module is not None
            and _is_reflective_member(module, node.attr)
            and not (
                module == "types"
                and node.attr in TYPES_THAT_ARE_HARMLESS_IN_A_TEST
                and _is_only_tested_for(context, file, node)
            )
        ):
            return DynamicAccess.IMPORT_MODULE, f"the use of {module}.{node.attr}"
    return None


def _is_trusted_member(module: str, name: str) -> bool:
    """Whether Rename may rely on what it is, so that code which replaces it, as in `datetime.date = fake`, may turn an
    object of the standard library into any other.
    """
    if module in _MODULES_WHOSE_FUNCTIONS_ARE_TRUSTED:
        return True
    member = standard_object(Symbol(SymbolKind.EXTERNAL, module, (), name))
    if member is None:  # only in another version or on another system, or None
        return module != "sys"
    return isinstance(member, (type, types.ModuleType))


def _why_patch_replaces_what_is_trusted(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Call
) -> tuple[DynamicAccess, str] | None:
    """`mock.patch("datetime.date")`, `mock.patch.multiple("datetime", date=fake)`, and `monkeypatch.setattr` with such
    a path. When they get the module itself, it counts as a use of the module as a value.
    """
    origin = origin_of_expression(context, file, node.func)
    function = getattr(node.func, "attr", getattr(node.func, "id", ""))
    if origin is not None and origin.name:
        function = origin.name.rpartition(".")[2]
    if function not in _FUNCTIONS_THAT_PATCH or (
        function == "setattr" and isinstance(node.func, ast.Name)
    ):
        return None
    given = [*node.args[:1], *(k.value for k in node.keywords if k.arg == "target")]
    if not given:
        return None
    target = given[0]
    path = None
    if isinstance(target, ast.Constant) and isinstance(target.value, str):
        path = target.value
    names = [k.arg for k in node.keywords if k.arg != "target"]
    if function == "multiple" and (path is None or None in names):
        paths = [f"builtins.{name}" for name in names if name is not None]
        is_known = None not in names
    elif function == "multiple":
        paths, is_known = [f"{path}.{name}" for name in names], True
    else:
        paths = [] if path is None else [path]
        gets_an_object = function == "setattr" and len(node.args) > 2
        is_known = bool(paths) or gets_an_object
    if not is_known and _may_patch(context):
        return (
            DynamicAccess.GETATTR,
            f"a use of {function} with a name that is not a literal",
        )
    for replaced in paths:
        if _is_path_of_a_trusted_object(context, replaced):
            return DynamicAccess.MATCHING_STRINGS, f"the replacement of {replaced}"
    return None


def _why_patch_is_a_value(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Name | ast.Attribute
) -> tuple[DynamicAccess, str] | None:
    """`replace = mock.patch`, after which `replace("datetime.date")` does not show that it patches."""
    origin = origin_of_expression(context, file, node)
    use = context.parents.of(file, node)
    if (
        origin is None
        or origin.name.rpartition(".")[2] not in {"multiple", "patch"}
        or "mock" not in f"{origin.module}.{origin.name}"
        or isinstance(use, ast.Attribute)
        or (isinstance(use, ast.Call) and use.func is node)
    ):
        return None
    return DynamicAccess.GETATTR, "the use of mock.patch as a value"


def _is_path_of_a_trusted_object(context: AnalyzedWorkspace, path: str) -> bool:
    if path in _BUILTINS_WHOSE_RESULT_IS_NOT_TRUSTED:
        return False
    member = _standard_member_of_path(path)
    if member is not None:
        return _is_trusted_member(*member)
    name = path.rpartition(".")[2]  # `main.date`, after `from datetime import date`
    return any(
        isinstance(
            standard_object(Symbol(SymbolKind.EXTERNAL, module, (), name)),
            (type, types.ModuleType),
        )
        for file in context.workspace.files.values()
        for node in ast.walk(file.tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for module in _modules_imported_by(node)
    )


def _may_patch(context: AnalyzedWorkspace) -> bool:
    """Also `requests.patch` is a function of that name."""
    return any(
        not _WORDS_OF_PATCHING.isdisjoint(re.findall(r"\w+", file.text))
        for file in context.workspace.files.values()
    )


def _standard_member_of_path(path: str) -> tuple[str, str] | None:
    """The module and the rest of `datetime.date.today`; None when it does not start with a standard module."""
    parts = path.split(".")
    for end in range(len(parts) - 1, 0, -1):
        module = ".".join(parts[:end])
        if parts[0] in STANDARD_LIBRARY_MODULES and (
            end == 1 or _is_standard_submodule(parts[:end])
        ):
            return module, ".".join(parts[end:])
    return None


def _is_standard_submodule(parts: list[str]) -> bool:
    found = standard_object(
        Symbol(SymbolKind.EXTERNAL, ".".join(parts[:-1]), (), parts[-1])
    )
    return isinstance(found, types.ModuleType)


def _is_only_tested_for(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Attribute
) -> bool:
    """`isinstance(x, types.MethodType)`, also in a tuple."""
    tested: ast.expr = node
    call = context.parents.of(file, node)
    if isinstance(call, ast.Tuple):
        tested, call = call, context.parents.of(file, call)
    return (
        isinstance(call, ast.Call)
        and call.args[1:] == [tested]
        and _is_call_of_builtin(context, file, call, {"isinstance"})
    )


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
        or _may_be_a_file_of_the_workspace(context, origin.module)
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
    functions = _FUNCTIONS_TAKING_AN_ATTRIBUTE_NAME & spelled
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
    """`type(x).__name__`, `type(x) is Order`, `print(type(x))`, and `isinstance(x, type)`, and
    `type(x)()`, but not `type(x).show(other)`, or `type(x) == other`, which gives the class to the other object's `__eq__`.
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
        return use.func is call or (
            call in use.args
            and _is_call_of_builtin(context, file, use, _BUILTINS_WRITING_TEXT)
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
            if any(
                name.partition(".")[0] not in known
                for name in _modules_imported_by(node)
            ):
                return True
    return False
