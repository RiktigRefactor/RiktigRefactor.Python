"""Whether a program can notice when the object that a variable holds is freed.

CPython frees an object when its last variable ends, and some objects then do something: a file is written and closed, a
suspended generator runs its `finally`, a `memoryview` unlocks its buffer, `__del__` runs code.
Weak references are not considered: see docs/limitations.md.
A value counts as unnoticeable only when it is proven to be of a type where nothing happens, and all that it holds is proven
too, or when it is read from where it stays: a variable that keeps it, an attribute, or an element.
A function holds its defaults and the variables around it, and most other objects hold the arguments that they are made from.
"""

import ast
import collections
import datetime
import functools
import io
import pathlib
import re
import types
import unittest
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.methods_of_containers import arguments_given_back, is_method_of_a_container
from riktigrefactor.names_looked_up import METHODS_LOGGING_AN_ARGUMENT
from riktigrefactor.objects_given_to_libraries import definitions_at_the_top_of_any_module, parameters_that_may_get
from riktigrefactor.semantics import Occurrence, OccurrenceRole, ScopeKind, Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile

_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_SCOPES_OF_THEIR_OWN = (*_FUNCTION_NODES, ast.ClassDef, ast.Lambda)
_LOOP_NODES = (ast.For, ast.AsyncFor, ast.While)
_COMPREHENSION_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_TRY_AND_WITH_NODES = (ast.Try, ast.TryStar, ast.With, ast.AsyncWith)
_TEMPLATE_NODES = tuple(getattr(ast, name) for name in ("TemplateStr",) if hasattr(ast, name))
_Function = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda

_OBJECTS_THAT_CLEAN_UP = {
    "bz2": "a file",
    "codecs.open": "a file",
    "gzip": "a file",
    "io.FileIO": "a file",
    "io.open": "a file",
    "lzma": "a file",
    "mmap": "a memory map",
    "os.fdopen": "a file",
    "os.popen": "a process",
    "os.scandir": "an open directory",
    "shelve.open": "a file",
    "socket": "a connection",
    "sqlite3.connect": "a connection",
    "subprocess.Popen": "a process",
    "tarfile": "a file",
    "tempfile.NamedTemporaryFile": "a temporary file",
    "tempfile.SpooledTemporaryFile": "a temporary file",
    "tempfile.TemporaryDirectory": "a temporary directory",
    "tempfile.TemporaryFile": "a temporary file",
    "tokenize.open": "a file",
    "urllib.request.urlopen": "a connection",
    "zipfile": "a file",
}
_CLASSES_WHOSE_FINALIZER_ONLY_FREES_MEMORY = (io.BytesIO, io.StringIO)
"""Their `__del__`, of `IOBase`, calls `close`, which only frees the buffer when a subclass does not override it."""
_METHODS_GIVING_AN_OBJECT_THAT_CLEANS_UP = {"getbuffer": "a view of a buffer", "makefile": "a file", "open": "a file"}
_CALLEES_WITH_A_PLAIN_RESULT = set(
    """
    abc ast base64 binascii bisect calendar cmath collections colorsys configparser contextlib.AbstractContextManager copy csv dataclasses datetime decimal difflib
    enum fnmatch fractions functools getpass gettext glob.glob hashlib heapq hmac html inspect io.BytesIO io.StringIO ipaddress itertools json
    keyword linecache locale logging math numbers operator os.cpu_count os.environ os.fspath os.getcwd os.getenv os.getpid os.listdir
    os.path os.sep os.stat os.urandom pathlib platform pprint random re reprlib secrets shlex shutil statistics string struct
    subprocess.check_output subprocess.run sys textwrap threading.Event threading.Lock threading.RLock time tokenize types typing
    typing_extensions unicodedata urllib.parse uuid zlib
    """.split()
)
"""Functions, classes, and whole modules of the standard library; what they give holds at most their arguments."""
_FUNCTIONS_GIVING_A_CALLABLE_WITH_A_PLAIN_RESULT = {
    "collections.namedtuple", "operator.attrgetter", "operator.itemgetter", "operator.methodcaller", "typing.NamedTuple",
}  # fmt: skip
_BUILTINS_HOLDING_THE_ARGUMENT = {"enumerate", "filter", "getattr", "iter", "map", "reversed", "zip"}
_BUILTINS_HOLDING_THE_ITEMS = {"dict", "frozenset", "list", "max", "min", "next", "set", "sorted", "sum", "tuple"}
_BUILTINS_WITH_A_PLAIN_RESULT = set(
    """
    abs all any ascii bin bool bytearray bytes callable chr complex delattr dir divmod exec float format globals hasattr hash hex
    id input int isinstance issubclass len locals object oct ord pow print range repr round setattr str
    """.split()
)
_BUILTINS_RUNNING_ANY_CODE = {"__import__", "anext", "breakpoint", "compile", "eval"}
_MANAGERS_GIVING_THE_ARGUMENT = {"contextlib.closing", "contextlib.nullcontext"}
_METHODS_TAKING_ITEMS_OUT = {"pop", "popitem", "popleft"}
_METHODS_WITH_A_PLAIN_RESULT = {
    name
    for plain in (
        str, bytes, bytearray, int, float, complex, list, tuple, dict, set, frozenset, range,
        datetime.datetime, datetime.date, datetime.timedelta, pathlib.Path, re.Pattern, re.Match,
    )
    for name in dir(plain)
    if not name.startswith("__")
} - {"open", *_METHODS_TAKING_ITEMS_OUT}  # fmt: skip
_TYPES_OF_TEXT_AND_NUMBERS = (str, bytes, bytearray, int, float, complex, bool)
_METHODS_GIVING_ONLY_NEW_TEXT_AND_NUMBERS = {
    name
    for kind in _TYPES_OF_TEXT_AND_NUMBERS
    for name, member in vars(kind).items()
    if not name.startswith("__") and not isinstance(member, (classmethod, staticmethod, types.ClassMethodDescriptorType))
} - {
    name
    for kind in (
        list, tuple, dict, set, frozenset, range, collections.deque, datetime.datetime, datetime.date, datetime.timedelta,
        pathlib.Path, re.Pattern, re.Match,
    )
    for name in dir(kind)
}  # fmt: skip
"""Methods of text and numbers, whose results are made of text and numbers only, and that no other plain type has; not the
class methods, which make an object of the class they are called on."""
_METHODS_PUTTING_IN_AN_ITEM = {"add", "append", "appendleft", "extend", "insert", "setdefault", "update"}
_METHODS_OF_CONTAINERS = {
    name
    for kind in (list, dict, set, collections.deque, collections.Counter, collections.defaultdict, collections.OrderedDict)
    for name in dir(kind)
    if not name.startswith("_")
}
"""They put in only their arguments."""
_METHODS_THAT_ONLY_KEEP_OR_READ_THEIR_ARGUMENTS = {
    *_METHODS_WITH_A_PLAIN_RESULT,
    *METHODS_LOGGING_AN_ARGUMENT,
    *(name for name in dir(unittest.TestCase) if name.startswith("assert") and "Raises" not in name),
}
_METHODS_GIVING_WHAT_HOLDS_NOTHING = {
    name
    for kind in (str, bytes, int, float, datetime.datetime, datetime.timedelta, re.Match)
    for name in dir(kind)
    if not name.startswith("__")
} - {*_METHODS_OF_CONTAINERS, "split", "rsplit", "splitlines", "groupdict"}
_BUILTINS_GIVING_WHAT_HOLDS_NOTHING = _BUILTINS_WITH_A_PLAIN_RESULT - {"dir", "globals", "locals"} | {"property", "slice"}
_BUILTINS_RUNNING_GIVEN_CODE = {"exec"}
_CALLEES_GIVING_WHAT_HOLDS_NOTHING = set(
    """
    base64 binascii cmath csv.reader csv.writer datetime decimal fractions functools.reduce getpass hashlib hmac html io.BytesIO io.StringIO json.dumps
    locale logging math os os.path pathlib platform random re.compile re.escape re.fullmatch re.match re.search re.sub secrets
    shutil string.Template struct textwrap.dedent textwrap.fill textwrap.indent threading.Event threading.Lock threading.RLock time
    unicodedata uuid zlib
    """.split()
) - {"os"}
"""What they give is immutable, or takes only text and bytes."""
_NODES_THAT_ONLY_READ = (
    ast.Expr, ast.Assert, ast.UnaryOp, ast.FormattedValue, ast.Delete, ast.Raise, ast.match_case, ast.Slice,
)  # fmt: skip
_NODES_WITH_THE_VALUE_OF_A_PART = (
    ast.BoolOp, ast.IfExp, ast.Starred, ast.Tuple, ast.List, ast.Set, ast.Dict, ast.ListComp, ast.SetComp, ast.DictComp,
    ast.GeneratorExp, ast.Await,
)  # fmt: skip
_SPECIAL_METHOD_OF_OPERATOR = {
    ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul", ast.MatMult: "matmul", ast.Div: "truediv", ast.FloorDiv: "floordiv",
    ast.Mod: "mod", ast.Pow: "pow", ast.LShift: "lshift", ast.RShift: "rshift", ast.BitOr: "or", ast.BitXor: "xor",
    ast.BitAnd: "and", ast.USub: "neg", ast.UAdd: "pos", ast.Invert: "invert",
}  # fmt: skip

_SPECIAL_METHOD_OF_COMPARISON = {ast.Eq: "eq", ast.NotEq: "ne", ast.Lt: "lt", ast.LtE: "le", ast.Gt: "gt", ast.GtE: "ge"}


@dataclass(frozen=True)
class Noticeable:
    what: str
    is_known: bool = True
    """False for a value that only is not proven to be unnoticeable."""


class ObjectLifetimes:
    def __init__(self, context: AnalyzedWorkspace, holders_may_let_go: bool = False) -> None:
        self.context = context
        self.holders_may_let_go = holders_may_let_go
        self._attributes_replaced: set[str] | None = None
        """True for the value that a variable held before code that runs later: by then a container, an object or a
        global variable that it was read from may have let it go, so the variable may be all that holds it."""
        self.bindings = context.bindings
        self.visited: set[tuple[str, int, bool]] = set()
        self.unnoticeable: set[tuple[str, int, bool]] = set()
        self.noticed: dict[tuple[str, int, bool], Noticeable] = {}
        self.depth = 0
        self.variables_have_ended = False
        """True in a function that was called: what its variables held is freed, unless the function gives it back."""
        self.functions: dict[str, list[tuple[SourceFile, ast.FunctionDef | ast.AsyncFunctionDef]]] = {}
        self.writes_of_attribute: dict[str, list[Occurrence]] = {}
        self.reads_of_attribute: dict[str, list[Occurrence]] = {}
        self.calls: dict[int, list[tuple[SourceFile, ast.Call]]] = {}
        for occurrence in context.bindings.occurrences:
            if occurrence.role is OccurrenceRole.ATTRIBUTE_WRITE:
                self.writes_of_attribute.setdefault(occurrence.symbol.name, []).append(occurrence)
            elif occurrence.role is OccurrenceRole.ATTRIBUTE_READ:
                self.reads_of_attribute.setdefault(occurrence.symbol.name, []).append(occurrence)
            elif occurrence.role is OccurrenceRole.DEFINITION and isinstance(occurrence.node, _FUNCTION_NODES):
                if occurrence.symbol.scope and occurrence.symbol.scope[-1].kind is ScopeKind.CLASS:
                    found = self.functions.setdefault(occurrence.symbol.name, [])
                    found.append((context.file(occurrence.file), occurrence.node))

    # ---- variables ----

    def held_by_binding(self, binding: Occurrence) -> Noticeable | None:
        """What the variable holds after this binding of it."""
        file = self.context.file(binding.file)
        node = binding.node
        if isinstance(node, _FUNCTION_NODES):
            return self._first([self._decorated(file, node), self._held_by_function(file, node)])
        if binding.role is OccurrenceRole.PARAMETER:
            return self._given_to_parameter(binding.scope.node, node)
        if binding.role in (OccurrenceRole.IMPORT_BINDING, OccurrenceRole.EXCEPT_NAME):
            return None  # a module stays, and the end of the except clause unbinds its variable
        if isinstance(node, ast.ClassDef):
            return None if not node.decorator_list else Noticeable("the result of a decorator", False)
        if binding.role is OccurrenceRole.MATCH_CAPTURE:
            while not isinstance(node, ast.Match):
                node = self.context.parents.of(file, node)
            return self.value(file, node.subject)
        parent = self.context.parents.of(file, node)
        is_unpacked = False
        while isinstance(parent, (ast.Tuple, ast.List, ast.Starred)):
            is_unpacked = True
            parent = self.context.parents.of(file, parent)
        if isinstance(parent, (ast.Assign, ast.AnnAssign, ast.NamedExpr, ast.AugAssign)):
            if parent.value is None:
                return None
            if is_unpacked and self.holders_may_let_go and isinstance(parent.value, (ast.Name, ast.Attribute, ast.Subscript)):
                return self._first([self.value(file, parent.value), self.element(file, parent.value)])
            return self.value(file, parent.value)
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
            return self.element(file, parent.iter)
        if isinstance(parent, ast.withitem):
            return self._entered(file, parent.context_expr)
        return Noticeable("a value", False)

    def _entered(self, file: SourceFile, manager: ast.expr) -> Noticeable | None:
        """The end of the with statement cleans up, but what a class or function of the workspace gives may have `__del__`."""
        if not isinstance(manager, ast.Call):
            return None
        origin = origin_of_expression(self.context, file, manager.func)
        if origin is not None and origin.kind is SymbolKind.EXTERNAL and _of_path(origin, _MANAGERS_GIVING_THE_ARGUMENT):
            found_in_arguments = self._any(file, manager.args)
            return found_in_arguments if self.holders_may_let_go else self._only_known(found_in_arguments)
        found = []
        for definition_file, definition in self._definitions(file, manager.func):
            if isinstance(definition, ast.FunctionDef) and definition.decorator_list:
                yielded = [n.value for n in _nodes_of_its_scope(definition) if isinstance(n, ast.Yield) and n.value is not None]
                key = ("entered", id(definition))
                found.append(self._in_called_function(key, lambda f=definition_file, y=yielded: self._any(f, y)))
            else:
                found.append(self._result_of_definition(definition_file, definition))
        return self._only_known(self._first(found))

    def _given_to_parameter(self, function: ast.AST, parameter: ast.AST) -> Noticeable | None:
        """What a call of the workspace makes for the parameter, so that only the parameter holds it."""
        if self.variables_have_ended or not isinstance(function, _FUNCTION_NODES):
            return None  # the arguments of the call are looked at with the call
        found = []
        for file, call in self._calls_of(function):
            for argument in [*call.args, *call.keywords]:
                if parameter in parameters_that_may_get(function, call, argument):
                    found.append(self.value(file, argument.value if isinstance(argument, ast.keyword) else argument))
        return self._only_known(self._first(found))

    def _calls_of(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[tuple[SourceFile, ast.Call]]:
        """The calls that can be of the function; those of a method are found by its name alone."""
        if id(function) in self.calls:
            return self.calls[id(function)]
        [definition] = [o for o in self.bindings.occurrences if o.node is function and o.role is OccurrenceRole.DEFINITION]
        scope = definition.symbol.scope
        if scope and scope[-1].kind is ScopeKind.CLASS:
            uses = self.reads_of_attribute.get(function.name, [])
        else:
            uses = self.bindings.occurrences_with_origin(definition.symbol)
        found = []
        for use in uses:
            file = self.context.file(use.file)
            parent = self.context.parents.of(file, use.node)
            if isinstance(parent, ast.Call) and parent.func is use.node:
                found.append((file, parent))
        self.calls[id(function)] = found
        return found

    @staticmethod
    def _only_known(found: Noticeable | None) -> Noticeable | None:
        return found if found is not None and found.is_known else None

    def _held_by_function(self, file: SourceFile, function: _Function) -> Noticeable | None:
        """The defaults, and the variables of the functions around it."""
        return self._visit(("function", id(function)), lambda: self._held_by_new_function(file, function))

    def _held_by_new_function(self, file: SourceFile, function: _Function) -> Noticeable | None:
        arguments = function.args
        return self._first([self._any(file, [*arguments.defaults, *arguments.kw_defaults]), self._held_by_closure(file, function)])

    def _held_by_closure(self, file: SourceFile, node: ast.AST) -> Noticeable | None:
        start, end = file.start_offset(node), file.end_offset(node)
        module = self.bindings.module_of_file(file.path)
        free: dict[Symbol, ast.Name] = {}
        for inner in ast.walk(node):
            for occurrence in module.occurrences_of_node(inner) if isinstance(inner, ast.Name) else ():
                scope = occurrence.symbol.scope
                if scope and scope[-1].kind is not ScopeKind.CLASS and not start <= scope[-1].start_offset < end:
                    free.setdefault(occurrence.symbol, inner)
        return self._any(file, free.values())

    # ---- what is put into an object ----

    def put_into(self, uses: Iterable[Occurrence]) -> Noticeable | None:
        """What the uses may put into the object that a variable holds, or into something that it holds.

        A container that the program visibly makes may hold anything after a use that is not known to only read it. Other
        objects are held elsewhere, or not proven themselves, so only what the uses put in directly counts.
        """
        found = []
        for use in uses:
            if self._is_put_in_directly(use) or self._is_made_mutable(use.symbol):
                found.append(self._put_by(self.context.file(use.file), use.node, use.symbol))
        return self._first(found)

    def _is_put_in_directly(self, use: Occurrence) -> bool:
        """`x.append(v)`, `x[k] = v`, and `x.a = v`, for the variable or attribute `x`."""
        file = self.context.file(use.file)
        holder = self.context.parents.of(file, use.node)
        if not isinstance(holder, (ast.Attribute, ast.Subscript)) or holder.value is not use.node:
            return False
        if isinstance(holder.ctx, ast.Store):
            return True
        parent = self.context.parents.of(file, holder)
        is_called = isinstance(parent, ast.Call) and parent.func is holder
        return is_called and isinstance(holder, ast.Attribute) and holder.attr in _METHODS_PUTTING_IN_AN_ITEM

    def _is_made_mutable(self, symbol: Symbol) -> bool:
        if symbol.kind is not SymbolKind.BINDING or not symbol.scope:
            return False
        return any(self._is_bound_to_what_may_be_filled(binding) for binding in self.bindings.binding_occurrences_of(symbol))

    def _is_bound_to_what_may_be_filled(self, binding: Occurrence) -> bool:
        file = self.context.file(binding.file)
        parent = self.context.parents.of(file, binding.node)
        while isinstance(parent, (ast.Tuple, ast.List, ast.Starred)):
            parent = self.context.parents.of(file, parent)
        if isinstance(parent, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
            return parent.value is not None and self._may_be_filled(file, parent.value, set())
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
            return self._may_be_filled(file, parent.iter, set(), is_operand=True)
        if isinstance(parent, ast.withitem):  # a manager of a library gives a file or the like
            manager = parent.context_expr
            return isinstance(manager, ast.Call) and bool(self._definitions(file, manager.func))
        return False

    def _may_be_filled(self, file: SourceFile, node: ast.expr, seen: set[int], is_operand: bool = False) -> bool:
        """Whether the expression makes an object that another object can be put into, or gives a part of one.

        What it only reads is held elsewhere. An operator gives such an object only for the displays among its operands.
        """
        if id(node) in seen:
            return False
        seen.add(id(node))
        if isinstance(node, (ast.List, ast.Set, ast.Dict, ast.ListComp, ast.SetComp, ast.DictComp)):
            return True
        if isinstance(node, (ast.Attribute, ast.Subscript)):
            return not is_operand and self._may_be_filled(file, node.value, seen)
        if isinstance(node, (ast.Tuple, ast.BoolOp, ast.IfExp, ast.Starred, ast.NamedExpr, ast.BinOp)):
            parts = [child for child in ast.iter_child_nodes(node) if isinstance(child, ast.expr)]
            is_operand = is_operand or isinstance(node, ast.BinOp)
            return any(self._may_be_filled(file, part, seen, is_operand) for part in parts)
        if isinstance(node, ast.Name):
            values = [self._assigned(binding) for binding in self._bindings_of(file, node)]
            return any(value is not None and self._may_be_filled(*value, seen, is_operand) for value in values)
        if not isinstance(node, ast.Call) or is_operand:
            return False
        origin = origin_of_expression(self.context, file, node.func)
        if origin is not None and origin.kind is SymbolKind.BUILTIN:
            return origin.name not in _BUILTINS_GIVING_WHAT_HOLDS_NOTHING
        if origin is not None and origin.kind is SymbolKind.EXTERNAL:
            return _of_path(origin, _CALLEES_GIVING_WHAT_HOLDS_NOTHING) is None
        definitions = self._definitions(file, node.func)
        if not definitions:
            return not (isinstance(node.func, ast.Attribute) and node.func.attr in _METHODS_GIVING_WHAT_HOLDS_NOTHING)
        return any(
            not isinstance(definition, ast.FunctionDef)
            or any(
                self._may_be_filled(definition_file, returned.value, seen)
                for returned in _nodes_of_its_scope(definition)
                if isinstance(returned, ast.Return) and returned.value is not None
            )
            for definition_file, definition in definitions
        )

    def _put_by(self, file: SourceFile, node: ast.AST, root: Symbol) -> Noticeable | None:
        """What is put into the object that the expression gives, which is the one in `root`, or is reached from it."""
        return self._visit(("put", id(node)), lambda: self._put_by_its_parent(file, node, root))

    def _put_by_its_parent(self, file: SourceFile, node: ast.AST, root: Symbol) -> Noticeable | None:
        parent = self.context.parents.of(file, node)
        unknown = Noticeable(f"what {_text(parent)} puts into it", False) if isinstance(parent, (ast.expr, ast.stmt)) else None
        if isinstance(node, (*_FUNCTION_NODES, ast.ClassDef, ast.arg)) or isinstance(getattr(node, "ctx", None), (ast.Store, ast.Del)):
            return None if isinstance(node, (ast.Name, ast.arg, *_FUNCTION_NODES, ast.ClassDef)) else self._stored(file, node, root)
        if isinstance(parent, ast.Attribute):
            return self._put_by(file, parent, root)
        if isinstance(parent, ast.Subscript):
            put = self._put_by(file, parent, root) if parent.value is node else None
            return self._first([put, self._put_by_operator(file, parent, node)])
        if isinstance(parent, ast.keyword):
            call = self.context.parents.of(file, parent)
            return self._put_by_call(file, call, parent, root) if isinstance(call, ast.Call) else None
        if isinstance(parent, ast.Call):
            return self._put_by_call(file, parent, node, root)
        if isinstance(parent, ast.Lambda):
            return self._put_by(file, parent, root)
        if isinstance(parent, ast.NamedExpr):
            return self._first([self._put_into_target(file, parent.target), self._put_by(file, parent, root)])
        if isinstance(parent, (ast.Assign, ast.AnnAssign)):
            targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            return self._first(self._put_into_target(file, target) for target in targets)
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
            return self._put_into_target(file, parent.target)
        if isinstance(parent, ast.withitem):
            return None if parent.optional_vars is None else self._put_into_target(file, parent.optional_vars)
        if isinstance(parent, ast.Match):
            module = self.bindings.module_of_file(file.path)
            captures = [o for case in parent.cases for n in ast.walk(case.pattern) for o in module.occurrences_of_node(n)]
            return self._first(self._put_through(o.symbol) for o in captures if o.role is OccurrenceRole.MATCH_CAPTURE)
        if isinstance(parent, ast.Return):
            return self._put_into_result(file, parent, root)
        if isinstance(parent, (ast.BinOp, ast.Compare, ast.AugAssign)):
            put = self._put_by(file, parent, root) if isinstance(parent, ast.BinOp) else None
            return self._first([put, self._put_by_operator(file, parent, node)])
        if isinstance(parent, _NODES_THAT_ONLY_READ) or isinstance(parent, (ast.IfExp, ast.While, ast.If)) and parent.test is node:
            return None
        if isinstance(parent, _NODES_WITH_THE_VALUE_OF_A_PART):
            return self._put_by(file, parent, root)
        if isinstance(parent, (ast.Yield, ast.YieldFrom)):
            return None
        if isinstance(parent, ast.arguments):
            function = self.context.parents.of(file, parent)
            every = [*parent.posonlyargs, *parent.args, *parent.kwonlyargs]
            put = [self._put_through_parameter(file, function, parameter) for parameter in every]
            return self._first([*put, *(self._given_by_any_call(function, parameter) for parameter in every)])
        return unknown or Noticeable("something", False)

    def _put_by_operator(self, file: SourceFile, node: ast.AST, operand: ast.AST) -> Noticeable | None:
        """The operators of builtin types put nothing in, but a special method of the workspace gets the other operands."""
        if isinstance(node, ast.Compare):
            names = {name for o in node.ops for name in _names_of_special_methods(_SPECIAL_METHOD_OF_COMPARISON.get(type(o), "contains"))}
        elif isinstance(node, ast.Subscript):
            names = {"__getitem__", "__setitem__", "__delitem__"}
        else:
            names = _names_of_special_methods(_SPECIAL_METHOD_OF_OPERATOR.get(type(node.op), ""))  # type: ignore[attr-defined]
        if not any(name in self.functions for name in names):
            return None
        return self._any(file, [n for n in ast.iter_child_nodes(node) if isinstance(n, ast.expr) and n is not operand])

    def _stored(self, file: SourceFile, node: ast.AST, root: Symbol) -> Noticeable | None:
        """`x.name = v`, `x[k] = v`, also as a part of a target, and `x[k] += v`."""
        if isinstance(node.ctx, ast.Del):  # type: ignore[attr-defined]
            return None
        statement = self.context.parents.of(file, node)
        while isinstance(statement, (ast.Tuple, ast.List, ast.Starred)):
            statement = self.context.parents.of(file, statement)
        if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            return None if statement.value is None else self._put_value(file, statement.value, root)
        return Noticeable(f"what {_text(node)} gets", False)

    def _put_value(self, file: SourceFile, value: ast.expr, root: Symbol) -> Noticeable | None:
        """What the value gives to the object; in another function than that of the variable, its own variables end."""
        function = self._function_around(file, value)
        if function is None or not self._is_other_function(file, function, root):
            return self._first([self.value(file, value), self.element(file, value)])
        found = [self._in_called_function(("given", id(value)), lambda: self._first([self._value(file, value), self._element(file, value)]))]
        module = self.bindings.module_of_file(file.path)
        for name in ast.walk(value):
            for occurrence in module.occurrences_of_node(name) if isinstance(name, ast.Name) else ():
                for binding in self.bindings.binding_occurrences_of(occurrence.symbol):
                    if binding.role is OccurrenceRole.PARAMETER and binding.scope.node is function:
                        found.append(self._given_by_any_call(function, binding.node))
        return self._first(found)

    def _given_by_any_call(self, function: ast.AST, parameter: ast.AST) -> Noticeable | None:
        if not isinstance(function, _FUNCTION_NODES):
            return Noticeable(f"the argument {getattr(parameter, 'arg', '')} of a lambda", False)
        return self._first(
            self.value(file, argument.value if isinstance(argument, ast.keyword) else argument)
            for file, call in self._calls_of(function)
            for argument in [*call.args, *call.keywords]
            if parameter in parameters_that_may_get(function, call, argument)
        )

    def _function_around(self, file: SourceFile, node: ast.AST | None) -> _Function | None:
        while node is not None and not isinstance(node, (*_FUNCTION_NODES, ast.Lambda)):
            node = self.context.parents.of(file, node)
        return node

    def _is_other_function(self, file: SourceFile, function: _Function, root: Symbol) -> bool:
        return root.scope != self.bindings.module_of_file(file.path).scope_of(function).path

    def _put_into_target(self, file: SourceFile, target: ast.expr) -> Noticeable | None:
        """Another variable holds it too; an attribute or an element keeps it."""
        module = self.bindings.module_of_file(file.path)
        names = [n for n in ast.walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
        return self._first(self._put_through(o.symbol) for name in names for o in module.occurrences_of_node(name))

    def _put_through(self, symbol: Symbol) -> Noticeable | None:
        return self._first([self._put_by(self.context.file(o.file), o.node, symbol) for o in self.bindings.occurrences_of(symbol)])

    def _put_into_result(self, file: SourceFile, node: ast.Return, root: Symbol) -> Noticeable | None:
        """A nested function gives its callers the variable of the function around it; other results are followed from the call."""
        function = self._function_around(file, node)
        if function is None or isinstance(function, ast.Lambda) or not self._is_other_function(file, function, root):
            return None
        definitions = self.bindings.module_of_file(file.path).occurrences_of_node(function)
        return self._first(self._put_through(o.symbol) for o in definitions if o.role is OccurrenceRole.DEFINITION)

    def _put_by_call(self, file: SourceFile, call: ast.Call, node: ast.AST, root: Symbol) -> Noticeable | None:
        callee = call.func
        others = [a.value if isinstance(a, ast.keyword) else a for a in [*call.args, *call.keywords] if a is not node]
        unknown = Noticeable(f"what {_text(callee)} puts into it", False)

        def given() -> list[Noticeable | None]:
            """The other arguments, and what is put into the result, which can be the object or a part of it."""
            return [*(self._put_value(file, other, root) for other in others), self._put_by(file, call, root)]

        if callee is node:
            definitions = self._definitions(file, callee)
            if definitions and all(isinstance(definition, ast.ClassDef) for _, definition in definitions):
                return None  # a new object gets the arguments, not the class
            return self._first([*given(), *self._put_by_callee(file, callee)])
        if isinstance(callee, ast.Lambda):
            return self._first([*given(), *self._put_by_function(file, callee, call, node)])
        origin = origin_of_expression(self.context, file, callee)
        if origin is not None and origin.kind is SymbolKind.BUILTIN:
            if origin.name in _BUILTINS_WITH_A_PLAIN_RESULT - _BUILTINS_RUNNING_GIVEN_CODE:
                return self._first(given()) if origin.name == "setattr" else None
            if origin.name in _BUILTINS_RUNNING_ANY_CODE | _BUILTINS_RUNNING_GIVEN_CODE:
                return unknown
            return self._first([*given(), *self._put_by_functions_among(file, others)])
        if origin is not None and origin.kind is SymbolKind.EXTERNAL:
            if not _of_path(origin, _CALLEES_WITH_A_PLAIN_RESULT):
                return unknown
            return self._first([*given(), *self._put_by_functions_among(file, others)])
        definitions = self._definitions(file, callee)
        if definitions:
            return self._first([*given(), *(p for f, d in definitions for p in self._put_by_function(f, d, call, node))])
        if isinstance(callee, ast.Attribute):
            if callee.attr not in _METHODS_THAT_ONLY_KEEP_OR_READ_THEIR_ARGUMENTS:
                return unknown
            return self._first([*given(), self._put_through_a_container_that_ends(file, callee.value)])
        values = [self._assigned(binding) for binding in self._bindings_of(file, callee)] if isinstance(callee, ast.Name) else []
        if len(values) == 1 and values[0] is not None and isinstance(values[0][1], ast.Lambda):
            return self._first([*given(), *self._put_by_function(*values[0], call, node)])
        return unknown

    def _put_by_functions_among(self, file: SourceFile, arguments: Iterable[ast.expr]) -> list[Noticeable | None]:
        """`map(fill, boxes)` calls the function with what it gets."""
        return [
            self._put_through_parameter(function_file, function, parameter)
            for argument in arguments
            for function_file, function in self._functions_given_as(file, argument)
            for parameter in [*function.args.posonlyargs, *function.args.args, *filter(None, [function.args.vararg])]
        ]

    def _functions_given_as(self, file: SourceFile, argument: ast.expr) -> list[tuple[SourceFile, _Function]]:
        if isinstance(argument, ast.Lambda):
            return [(file, argument)]
        if not isinstance(argument, (ast.Name, ast.Attribute)):
            return []
        return [(f, d) for f, d in self._definitions(file, argument) if isinstance(d, _FUNCTION_NODES)]

    def _put_through_a_container_that_ends(self, file: SourceFile, container: ast.expr) -> Noticeable | None:
        """A container keeps what is put into it, unless its variable is deleted or assigned again."""
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(container) if isinstance(container, ast.Name) else []
        for symbol in {o.symbol for o in occurrences if o.symbol.kind is SymbolKind.BINDING and o.symbol.scope}:
            bindings = self.bindings.binding_occurrences_of(symbol)
            is_deleted = any(o.role is OccurrenceRole.DELETE for o in self.bindings.occurrences_of(symbol))
            if is_deleted or len(bindings) > 1 or self._is_rebound(file, bindings[0].node):
                return self._put_through(symbol)
        return None

    def _put_by_callee(self, file: SourceFile, callee: ast.expr) -> list[Noticeable | None]:
        """What calling a method of the object, or an object that is reached from it, puts in beside the arguments."""
        if not isinstance(callee, ast.Attribute):
            return []
        definitions = self.functions.get(callee.attr, [])
        if not definitions and callee.attr not in _METHODS_OF_CONTAINERS:
            return [Noticeable(f"what {_text(callee)} puts into it", False)]
        return [
            self._put_through_parameter(definition_file, function, parameter)
            for definition_file, function in definitions
            for parameter in [*function.args.posonlyargs, *function.args.args][:1]
        ]

    def _put_by_function(self, file: SourceFile, function: ast.AST, call: ast.Call, argument: ast.AST) -> list[Noticeable | None]:
        if isinstance(function, ast.ClassDef):
            functions = [s for s in function.body if isinstance(s, _FUNCTION_NODES) and s.name in ("__init__", "__new__")]
            return [put for inner in functions for put in self._put_by_function(file, inner, call, argument)]
        return [self._put_through_parameter(file, function, p) for p in parameters_that_may_get(function, call, argument)]

    def _put_through_parameter(self, file: SourceFile, function: _Function, parameter: ast.arg) -> Noticeable | None:
        [symbol] = {o.symbol for o in self.bindings.module_of_file(file.path).occurrences_of_node(parameter)}
        return self._in_called_function(("parameter", id(parameter)), lambda: self._put_through(symbol))

    def _contents(self, file: SourceFile, container: ast.expr) -> Noticeable | None:
        """What a container holds that an element is taken out of, followed through every binding that gives the container;
        what cannot be followed exactly is unproven."""
        if isinstance(container, ast.Attribute):
            bound, uses = self.writes_of_attribute.get(container.attr, []), self.reads_of_attribute.get(container.attr, [])
        elif isinstance(container, ast.Name):
            occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(container)
            symbols = {origin for o in occurrences for origin in self.bindings.meanings.of_name(o).possible}
            bound = [b for symbol in symbols for b in self.bindings.binding_occurrences_of(symbol)]
            uses = [use for symbol in symbols for use in self.bindings.occurrences_of(symbol)]
        else:
            return self._contents_of_value(file, container)
        if not bound or any(b.role is OccurrenceRole.PARAMETER for b in bound):
            return Noticeable(f"an element of {_text(container)}", False)
        return self._first([self.put_into(uses), *(self._contents_after(binding) for binding in bound)])

    def _contents_after(self, binding: Occurrence) -> Noticeable | None:
        """What the container that the binding gives holds: an assignment of the whole value, or a loop over a display."""
        assigned = self._assigned(binding)
        if assigned is not None:
            return self._contents_of_value(*assigned)
        file = self.context.file(binding.file)
        parent = self.context.parents.of(file, binding.node)
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)) and parent.target is binding.node:
            if isinstance(parent.iter, (ast.Tuple, ast.List, ast.Set)):
                return self._first(self._contents_of_value(file, element) for element in parent.iter.elts)
        return Noticeable(f"what {binding.symbol.name} holds", False)

    def _contents_of_value(self, file: SourceFile, node: ast.expr) -> Noticeable | None:
        """What the container that the expression gives holds."""
        if isinstance(node, (ast.Name, ast.Attribute)):
            return self._visit(("contents", id(node)), lambda: self._contents(file, node))
        if isinstance(node, (ast.Constant, ast.JoinedStr)):
            return None
        if isinstance(node, ast.IfExp):
            return self._first([self._contents_of_value(file, node.body), self._contents_of_value(file, node.orelse)])
        if isinstance(node, ast.BoolOp):
            return self._first(self._contents_of_value(file, value) for value in node.values)
        if isinstance(node, ast.NamedExpr):
            return self._contents_of_value(file, node.value)
        if isinstance(node, ast.Subscript):
            return self._contents_of_value(file, node.value)  # the items of an item are reached from the container
        if isinstance(node, (ast.Tuple, ast.List, ast.Set, ast.Dict, *_COMPREHENSION_NODES)):
            return self.element(file, node)
        if isinstance(node, ast.Call):
            return self._contents_of_result(file, node)
        return Noticeable(f"what {_text(node)} holds", False)

    def _contents_of_result(self, file: SourceFile, call: ast.Call) -> Noticeable | None:
        """A copy of a container holds what the container held; other results hold what iterating over them gives."""
        origin = origin_of_expression(self.context, file, call.func)
        if origin is not None and origin.kind is SymbolKind.BUILTIN and origin.name in _BUILTINS_HOLDING_THE_ITEMS | _BUILTINS_HOLDING_THE_ARGUMENT:
            if origin.name != "map":
                return self._first(self._contents_of_value(file, argument) for argument in call.args)
        callee = call.func
        if isinstance(callee, ast.Attribute) and callee.attr in _METHODS_WITH_A_PLAIN_RESULT and not self.functions.get(callee.attr):
            given_back = _arguments_given_back(callee.attr, call)
            return self._first([self._contents_of_value(file, callee.value), *(self._contents_of_value(file, a) for a in given_back)])
        return self._first([self.element(file, call), self._result(file, call)])

    # ---- expressions ----

    def value(self, file: SourceFile, node: ast.expr) -> Noticeable | None:
        return self._visit(("value", id(node)), lambda: self._value(file, node))

    def element(self, file: SourceFile, node: ast.expr) -> Noticeable | None:
        """What iterating over the expression gives."""
        return self._visit(("element", id(node)), lambda: self._element(file, node))

    def _visit(self, node: tuple[str, int], search: Callable[[], Noticeable | None]) -> Noticeable | None:
        """Searches each expression and function once."""
        key = (*node, self.variables_have_ended)
        if key in self.noticed:
            return self.noticed[key]
        if key in self.visited or key in self.unnoticeable:
            return None
        self.visited.add(key)
        self.depth += 1
        try:
            found = search()
        finally:
            self.depth -= 1
        if found is not None:
            self.noticed[key] = found  # the caller may not count it, and another one may
        if self.depth == 0:
            if self.visited.isdisjoint(self.noticed):
                self.unnoticeable |= self.visited
            self.visited.clear()
        return found

    def _any(self, file: SourceFile, nodes: Iterable[ast.expr | None]) -> Noticeable | None:
        for node in nodes:
            found = None if node is None else self.value(file, node)
            if found is not None:
                return found
        return None

    def _value(self, file: SourceFile, node: ast.expr) -> Noticeable | None:
        if isinstance(node, ast.Name):
            return self._held_by_name(file, node)
        if isinstance(node, ast.Attribute):
            if self.holders_may_let_go and self._attribute_may_be_replaced(node.attr):
                return Noticeable(f"the value of the attribute {node.attr}, which the object may have let go", False)
            return self._first([self._held_by_attribute(node.attr), self.value(file, node.value)])
        if isinstance(node, ast.Subscript):
            return self.element(file, node.value)
        if isinstance(node, ast.Call):
            return self._result(file, node)
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            return self._any(file, node.elts)
        if isinstance(node, ast.Dict):
            return self._any(file, [*node.keys, *node.values])
        if isinstance(node, ast.GeneratorExp):
            return self._first([self._any(file, [generator.iter for generator in node.generators]), self._held_by_closure(file, node)])
        if isinstance(node, ast.Lambda):
            return self._held_by_function(file, node)
        if isinstance(node, ast.Slice):
            return self._any(file, [node.lower, node.upper, node.step])
        if isinstance(node, _TEMPLATE_NODES):
            return self._any(file, [value.value for value in node.values if not isinstance(value, ast.Constant)])
        if isinstance(node, (ast.ListComp, ast.SetComp)):
            return self.value(file, node.elt)
        if isinstance(node, ast.DictComp):
            return self._any(file, [node.key, node.value])
        if isinstance(node, ast.BoolOp):
            return self._any(file, node.values)
        if isinstance(node, ast.IfExp):
            return self._any(file, [node.body, node.orelse])
        if isinstance(node, (ast.Starred, ast.NamedExpr)):
            return self.value(file, node.value)
        if isinstance(node, (ast.BinOp, ast.UnaryOp)):
            return self._of_operator(file, node)
        if isinstance(node, (ast.Await, ast.YieldFrom)):
            return Noticeable("the result of a coroutine or generator", False)
        if isinstance(node, ast.Compare):
            methods = [f"__{_SPECIAL_METHOD_OF_COMPARISON.get(type(operator))}__" for operator in node.ops]
            definitions = [definition for method in methods for definition in self.functions.get(method, [])]
            found = [self._result_of_definition(*definition) for definition in definitions]
            return self._first([*found, self._any(file, [node.left, *node.comparators] if definitions else [])])
        if isinstance(node, (ast.Constant, ast.JoinedStr, ast.Yield)):
            return None  # plain; or what the caller sent, and holds
        return Noticeable(_text(node), False)

    def _of_operator(self, file: SourceFile, node: ast.BinOp | ast.UnaryOp) -> Noticeable | None:
        """Operators give plain values, such as numbers and strings, except those that a class of the workspace defines."""
        name = _SPECIAL_METHOD_OF_OPERATOR.get(type(node.op))
        is_defined_here = False
        for method in () if name is None else (f"__{name}__", f"__r{name}__"):
            for definition in self.functions.get(method, []):
                found = self._result_of_function(*definition)
                if found is not None:
                    return found
                is_defined_here = True
        operands = [node.left, node.right] if isinstance(node, ast.BinOp) else [node.operand]
        holding = (ast.BinOp, ast.List, ast.Tuple, ast.ListComp)
        return self._any(file, [o for o in operands if is_defined_here or isinstance(o, holding)])

    def _held_by_name(self, file: SourceFile, node: ast.Name) -> Noticeable | None:
        """None when the variable keeps the object; otherwise what its bindings give it."""
        [first, *others] = self.bindings.module_of_file(file.path).occurrences_of_node(node) or [None]
        if self.holders_may_let_go and first is not None and not others and first.symbol.kind is SymbolKind.BINDING and not first.symbol.scope:
            return self._first(self.held_by_binding(binding) for binding in self.bindings.binding_occurrences_of(first.symbol))
        if first is None or others or first.symbol.kind is not SymbolKind.BINDING or not first.symbol.scope:
            return None
        bindings = self.bindings.binding_occurrences_of(first.symbol)
        if any(binding.role is OccurrenceRole.EXCEPT_NAME for binding in bindings):
            return Noticeable("an exception, which holds the variables of the functions that it came through", False)
        is_kept = len(bindings) == 1 and not self._is_rebound(file, bindings[0].node)
        is_deleted = any(o.role is OccurrenceRole.DELETE for o in self.bindings.occurrences_of(first.symbol))
        if self.variables_have_ended:
            put = self._visit(("uses", id(node)), lambda: self.put_into(self.bindings.occurrences_of(first.symbol)))
            return self._first([put, *(self.held_by_binding(binding) for binding in bindings)])
        if is_kept and not is_deleted:
            return None
        return self._first(self.held_by_binding(binding) for binding in bindings)

    def _is_rebound(self, file: SourceFile, node: ast.AST | None) -> bool:
        """Whether a loop or comprehension repeats the binding."""
        while node is not None and not isinstance(node, _SCOPES_OF_THEIR_OWN):
            if isinstance(node, (*_LOOP_NODES, *_COMPREHENSION_NODES)):
                return True
            node = self.context.parents.of(file, node)
        return False

    @staticmethod
    def _first(found: Iterable[Noticeable | None]) -> Noticeable | None:
        """A known one, if there is one."""
        every = [noticeable for noticeable in found if noticeable is not None]
        return min(every, key=lambda noticeable: not noticeable.is_known, default=None)

    def _attribute_read_by_getattr_stays(self, arguments: list[ast.expr]) -> bool:
        if len(arguments) != 2 or not isinstance(arguments[1], ast.Constant) or not isinstance(arguments[1].value, str):
            return False
        return not self._attribute_may_be_replaced(arguments[1].value)

    def _attribute_may_be_replaced(self, name: str) -> bool:
        """Whether code of the workspace may assign or delete an attribute with the name, or any attribute by a name that
        is not a literal; then an object may let go of what it held there."""
        if self._attributes_replaced is None:
            names: set[str] = set(self.writes_of_attribute)
            names |= {o.symbol.name for o in self.bindings.occurrences if o.role is OccurrenceRole.ATTRIBUTE_DELETE}
            for file in self.context.workspace.files.values():
                for node in ast.walk(file.tree):
                    if isinstance(node, ast.Attribute) and node.attr == "__dict__" or isinstance(node, ast.Name) and node.id == "vars":
                        names.add("*")
                    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("setattr", "delattr"):
                        literal = node.args[1] if len(node.args) > 1 else None
                        is_literal = isinstance(literal, ast.Constant) and isinstance(literal.value, str)
                        names.add(literal.value if is_literal else "*")
            self._attributes_replaced = names
        return name in self._attributes_replaced or "*" in self._attributes_replaced

    def _held_by_attribute(self, name: str) -> Noticeable | None:
        """The object keeps it, unless a property makes it, or a method other than `__init__` can replace it."""
        found = [self._result_of_definition(*definition) for definition in self.functions.get(name, []) if definition[1].decorator_list]
        writes = self.writes_of_attribute.get(name, [])
        if any(getattr(write.scope.node, "name", None) != "__init__" for write in writes):
            found += [self.held_by_binding(write) for write in writes]
        return self._first(found)

    def _element(self, file: SourceFile, node: ast.expr) -> Noticeable | None:
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            return self._any(file, node.elts)
        if isinstance(node, ast.Dict):
            return self._any(file, [*node.keys, *node.values])
        if isinstance(node, (ast.GeneratorExp, ast.ListComp, ast.SetComp)):
            return self.value(file, node.elt)
        if isinstance(node, ast.DictComp):
            return self._any(file, [node.key, node.value])
        if isinstance(node, (ast.IfExp, ast.BoolOp)):
            parts = node.values if isinstance(node, ast.BoolOp) else [node.body, node.orelse]
            return self._first(self.element(file, part) for part in parts)
        if isinstance(node, (ast.Starred, ast.NamedExpr)):
            return self.element(file, node.value)
        if isinstance(node, ast.Name):
            if self.holders_may_let_go:
                symbols = {o.symbol for o in self.bindings.module_of_file(file.path).occurrences_of_node(node)}
                uses = [use for symbol in symbols for use in self.bindings.occurrences_of(symbol)]
                return self._first([self._contents_of_variable(file, node), self.put_into(uses)])
            if self.variables_have_ended:
                return self.value(file, node)
            values = [self._assigned(binding) for binding in self._bindings_of(file, node)]
            return self._first(self.element(*value) for value in values if value is not None and isinstance(value[1], ast.Call))
        if isinstance(node, ast.Call):
            return self._element_of_result(file, node)
        if isinstance(node, (ast.Await, ast.YieldFrom)):
            return self.value(file, node)
        if self.holders_may_let_go:
            if isinstance(node, ast.Subscript) and not isinstance(node.value, (ast.Name, ast.Attribute, ast.Subscript)):
                return self.element(file, node.value)  # a slice of what was just made
            if isinstance(node, (ast.Attribute, ast.Subscript)):
                return Noticeable(f"an element of {_text(node)}, which may have let it go", False)
            return self.value(file, node)  # the elements are part of a value made here
        return None  # an attribute or an element keeps what it holds

    def _contents_of_variable(self, file: SourceFile, node: ast.Name) -> Noticeable | None:
        """What iterating over the values that the variable's bindings give may give."""
        if self._is_an_enumeration(file, node):
            return None  # its members, which the class holds
        bindings = self._bindings_of(file, node)
        if not bindings:
            return Noticeable(f"an element of {node.id}", False)
        found: list[Noticeable | None] = []
        for binding in bindings:
            assigned = self._assigned(binding)
            found.append(self.element(*assigned) if assigned is not None else self.held_by_binding(binding))
        return self._first(found)

    def _is_an_enumeration(self, file: SourceFile, node: ast.Name) -> bool:
        """A class of the workspace bound once, with a base of the module `enum` and nothing else that could iterate."""
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(node)
        bindings = [b for o in occurrences for b in self.bindings.binding_occurrences_of(o.symbol)]
        if len(bindings) != 1 or not isinstance(bindings[0].node, ast.ClassDef) or bindings[0].node.keywords:
            return False
        bases = [origin_of_expression(self.context, self.context.file(bindings[0].file), base) for base in bindings[0].node.bases]
        return bool(bases) and all(
            base is not None and base.kind is SymbolKind.EXTERNAL and base.module == "enum" for base in bases
        )

    def _bindings_of(self, file: SourceFile, node: ast.Name) -> list[Occurrence]:
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(node)
        return [b for o in occurrences if o.symbol.scope for b in self.bindings.binding_occurrences_of(o.symbol)]

    def _assigned(self, binding: Occurrence) -> tuple[SourceFile, ast.expr] | None:
        file = self.context.file(binding.file)
        parent = self.context.parents.of(file, binding.node)
        if isinstance(parent, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and parent.value is not None:
            return file, parent.value
        return None

    def _element_of_result(self, file: SourceFile, call: ast.Call) -> Noticeable | None:
        origin = origin_of_expression(self.context, file, call.func)
        if origin is not None and origin.kind is SymbolKind.BUILTIN:
            if origin.name == "map" and call.args:
                return self._result_of_callee(file, call.args[0], None)
            if origin.name in _BUILTINS_HOLDING_THE_ARGUMENT | _BUILTINS_HOLDING_THE_ITEMS:
                return self._first(self.element(file, argument) for argument in call.args)
            return None  # such as the lines of a file and the numbers of a range
        definitions = self._definitions(file, call.func)
        if not definitions:
            return self._result(file, call)
        return self._first(
            [*(self._in_called_function(("elements", id(d)), lambda: self._elements_given_by(f, d)) for f, d in definitions)]
        )

    def _elements_given_by(self, file: SourceFile, function: ast.AST) -> Noticeable | None:
        if not isinstance(function, ast.FunctionDef) or function.decorator_list:
            return Noticeable(f"an element of what {function.name} gives", False)
        return self._first(
            self.value(file, n.value) if isinstance(n, ast.Yield) else self.element(file, n.value)
            for n in _nodes_of_its_scope(function)
            if isinstance(n, (ast.Yield, ast.YieldFrom, ast.Return)) and n.value is not None
        )

    # ---- calls ----

    def _result(self, file: SourceFile, call: ast.Call) -> Noticeable | None:
        return self._result_of_callee(file, call.func, call)

    def _result_of_callee(self, file: SourceFile, callee: ast.expr, call: ast.Call | None) -> Noticeable | None:
        arguments = [] if call is None else [*call.args, *(keyword.value for keyword in call.keywords)]
        unknown = Noticeable(f"the result of {_text(callee)}", False)
        if isinstance(callee, ast.Lambda):
            return self.value(file, callee.body)
        origin = origin_of_expression(self.context, file, callee)
        if origin is not None and origin.kind is SymbolKind.BUILTIN:
            return self._result_of_builtin(file, origin.name, arguments)
        if origin is not None and origin.kind is SymbolKind.EXTERNAL:
            what = _of_path(origin, _OBJECTS_THAT_CLEAN_UP)
            if what is not None:
                return Noticeable(_OBJECTS_THAT_CLEAN_UP[what])
            if not _of_path(origin, _CALLEES_WITH_A_PLAIN_RESULT):
                return unknown
            if is_class_whose_objects_do_something_when_freed(origin):
                return Noticeable(f"a {origin.module}.{origin.name}, which has __del__")
            made = [
                self.value(file, argument.body) if isinstance(argument, ast.Lambda) else self._result_of_definition(f, d)
                for argument in arguments
                if isinstance(argument, (ast.Name, ast.Attribute, ast.Lambda))
                for f, d in ([(file, argument)] if isinstance(argument, ast.Lambda) else self._definitions(file, argument))
            ]
            if _of_path(origin, {"collections.defaultdict"}):
                made += [self._result_of_callee(file, factory, None) for factory in arguments[:1]]
            # It may give back what its arguments hold, as heapq.heappop does, unless that is proven to be unnoticeable.
            held = [self._contents_of_value(file, a) for a in arguments if not isinstance(a, (ast.Lambda, ast.Constant))]
            return self._first([*made, self._any(file, arguments), *held])
        definitions = self._definitions(file, callee)
        if definitions:
            found = [self._result_of_definition(f, d) for f, d in definitions]
            receiver = [callee.value] if isinstance(callee, ast.Attribute) else []
            return self._first([*found, self._any(file, [*receiver, *arguments])])
        own_class = self._class_that_it_names(file, callee)
        if own_class is not None:
            return self._first([self._result_of_definition(file, own_class), self._any(file, arguments)])
        if self._gives_plain_results(file, callee):
            return self._any(file, arguments)
        if not isinstance(callee, ast.Attribute):
            value = None
            if isinstance(callee, ast.Name):
                assigned = [self._assigned(binding) for binding in self._bindings_of(file, callee)]
                value = assigned[0] if len(assigned) == 1 else None
            return self._result_of_callee(*value, call) if value is not None and id(value[1]) != id(callee) else unknown
        if callee.attr in _METHODS_GIVING_AN_OBJECT_THAT_CLEANS_UP:
            return Noticeable(_METHODS_GIVING_AN_OBJECT_THAT_CLEANS_UP[callee.attr])
        if self._is_of_unknown_type(file, callee.value):
            return unknown
        given_back = _arguments_given_back(callee.attr, call)
        if callee.attr in _METHODS_TAKING_ITEMS_OUT:
            return self._first([self._contents(file, callee.value), self._any(file, given_back)])
        if callee.attr in _METHODS_GIVING_ONLY_NEW_TEXT_AND_NUMBERS:
            return None
        if callee.attr in _METHODS_WITH_A_PLAIN_RESULT:
            return self._any(file, [callee.value, *given_back])  # a copy, a view, or an iterator of what it holds
        return unknown

    def _class_that_it_names(self, file: SourceFile, callee: ast.expr) -> ast.ClassDef | None:
        """The class for `cls` in a class method, and for `self.__class__`."""
        names_the_class = not (isinstance(callee, ast.Attribute) and callee.attr == "__class__")
        if not names_the_class:
            callee = callee.value
        function = self.context.parents.of(file, callee)
        while function is not None and not isinstance(function, _SCOPES_OF_THEIR_OWN):
            function = self.context.parents.of(file, function)
        if not isinstance(callee, ast.Name) or not isinstance(function, _FUNCTION_NODES):
            return None
        class_node = self.context.parents.of(file, function)
        parameters = [*function.args.posonlyargs, *function.args.args]
        is_first = bool(parameters) and parameters[0].arg == callee.id and len(self._bindings_of(file, callee)) == 1
        is_class_method = any(isinstance(d, ast.Name) and d.id == "classmethod" for d in function.decorator_list)
        return class_node if is_first and names_the_class is is_class_method and isinstance(class_node, ast.ClassDef) else None

    def _gives_plain_results(self, file: SourceFile, callee: ast.expr) -> bool:
        """Whether the callee is a variable for a named tuple class and the like."""
        if not isinstance(callee, ast.Name):
            return False
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(callee)
        bindings = [b for o in occurrences for b in self.bindings.bindings_that_may_give(o)]
        values = [self._assigned(binding) for binding in bindings]
        for value in values:
            origin = None
            if value is not None and isinstance(value[1], ast.Call):
                origin = origin_of_expression(self.context, value[0], value[1].func)
            if origin is None or origin.kind is not SymbolKind.EXTERNAL:
                return False
            if not _of_path(origin, _FUNCTIONS_GIVING_A_CALLABLE_WITH_A_PLAIN_RESULT):
                return False
        return bool(values)

    def _is_of_unknown_type(self, file: SourceFile, receiver: ast.expr) -> bool:
        """Whether it is the result of a call that is not proven to be plain."""
        if isinstance(receiver, ast.Call):
            return self.value(file, receiver) is not None
        if isinstance(receiver, ast.Name):
            values = [self._assigned(binding) for binding in self._bindings_of(file, receiver)]
        elif isinstance(receiver, ast.Attribute) and receiver.attr not in ("__name__", "__qualname__", "__module__", "__doc__"):
            values = [self._assigned(write) for write in self.writes_of_attribute.get(receiver.attr, [])]
        else:
            values = []
        return any(v is not None and isinstance(v[1], ast.Call) and self.value(*v) is not None for v in values)

    def _result_of_builtin(self, file: SourceFile, name: str, arguments: list[ast.expr]) -> Noticeable | None:
        if name == "open":
            return Noticeable("a file")
        if name == "memoryview":
            return Noticeable("a view of a buffer")
        if name == "getattr" and self.holders_may_let_go and not self._attribute_read_by_getattr_stays(arguments):
            return Noticeable("the value of an attribute, which the object may have let go", False)
        if name in _BUILTINS_HOLDING_THE_ARGUMENT:
            return self._any(file, arguments)
        if name in _BUILTINS_HOLDING_THE_ITEMS:
            return self._first([*(self.element(file, argument) for argument in arguments), self._any(file, arguments)])
        if name in _BUILTINS_WITH_A_PLAIN_RESULT:
            return None
        if name in _BUILTINS_RUNNING_ANY_CODE:
            return Noticeable(f"the result of {name}", False)
        return self._any(file, arguments)  # such as an exception, a slice, or a property

    def _definitions(self, file: SourceFile, callee: ast.expr) -> list[tuple[SourceFile, ast.AST]]:
        """The functions and classes of the workspace that the callee can be; a method by its name alone."""
        origin = origin_of_expression(self.context, file, callee)
        if origin is None:
            return []
        if origin.kind is SymbolKind.ATTRIBUTE:
            return list(self.functions.get(origin.name, []))
        if origin.kind is SymbolKind.UNRESOLVED_NAME and origin.module in self.bindings.modules:
            return list(definitions_at_the_top_of_any_module(self.context, origin.name))
        bindings = self.bindings.binding_occurrences_of(origin)
        if any(not isinstance(b.node, (*_FUNCTION_NODES, ast.ClassDef)) for b in bindings):
            return []
        return [(self.context.file(b.file), b.node) for b in bindings]

    def _result_of_definition(self, file: SourceFile, definition: ast.AST) -> Noticeable | None:
        if isinstance(definition, ast.ClassDef):
            return self._in_called_function(("result", id(definition)), lambda: self._new_object(file, definition))
        return self._in_called_function(("result", id(definition)), lambda: self._result_of_function(file, definition))

    def _in_called_function(self, node: tuple[str, int], search: Callable[[], Noticeable | None]) -> Noticeable | None:
        had_ended, self.variables_have_ended = self.variables_have_ended, True
        try:
            return self._visit(node, search)
        finally:
            self.variables_have_ended = had_ended

    def _decorated(self, file: SourceFile, function: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> Noticeable | None:
        for decorator in function.decorator_list:
            origin = origin_of_expression(self.context, file, decorator.func if isinstance(decorator, ast.Call) else decorator)
            is_plain = origin is not None and (
                origin.kind is SymbolKind.BUILTIN
                or (origin.kind is SymbolKind.EXTERNAL and _of_path(origin, _CALLEES_WITH_A_PLAIN_RESULT))
            )
            if not is_plain:
                return Noticeable(f"what the decorator {_text(decorator)} gives", False)
        return None

    def _result_of_function(self, file: SourceFile, function: ast.FunctionDef | ast.AsyncFunctionDef) -> Noticeable | None:
        if isinstance(function, ast.AsyncFunctionDef):
            return Noticeable("a coroutine")
        decorated = self._decorated(file, function)
        if decorated is not None:
            return decorated
        nodes = list(_nodes_of_its_scope(function))
        if any(isinstance(node, (ast.Yield, ast.YieldFrom)) for node in nodes):
            if any(isinstance(node, _TRY_AND_WITH_NODES) for node in nodes):
                return Noticeable("a generator that cleans up")
            return self._first(
                self.value(file, node.value) for node in nodes if isinstance(node, (ast.Assign, ast.NamedExpr, ast.YieldFrom))
            )
        return self._first(self.value(file, n.value) for n in nodes if isinstance(n, ast.Return) and n.value is not None)

    def _new_object(self, file: SourceFile, class_node: ast.ClassDef) -> Noticeable | None:
        """An object of the class, which holds what its methods assign to `self.name`."""
        names = _names_bound_in_the_body_of(class_node)
        if "__del__" in names:
            return Noticeable(f"a {class_node.name}, which has __del__")
        if "__new__" in names or class_node.keywords:
            return Noticeable(f"a {class_node.name}", False)
        elsewhere = self._finalizer_may_be_set_by()
        if elsewhere is not None:
            return Noticeable(f"a {class_node.name}, whose class may get __del__ from {elsewhere}")
        decorated = self._decorated(file, class_node)
        if decorated is not None:
            return decorated
        finalized_base = self._standard_base_with_a_finalizer(file, class_node, set())
        if finalized_base is not None and any(isinstance(s, _FUNCTION_NODES) for s in class_node.body):
            return Noticeable(
                f"a {class_node.name}, whose base {finalized_base} has __del__, which may call the methods it overrides"
            )
        for base in class_node.bases:
            definitions = self._definitions(file, base)
            origin = origin_of_expression(self.context, file, base.value if isinstance(base, ast.Subscript) else base)
            is_builtin = origin is not None and origin.kind is SymbolKind.BUILTIN
            is_plain = origin is not None and origin.kind is SymbolKind.EXTERNAL and _of_path(origin, _CALLEES_WITH_A_PLAIN_RESULT)
            if not definitions and not is_builtin and not is_plain and not self._gives_plain_results(file, base):
                return Noticeable(f"a {class_node.name}", False)
            found = self._first(self._result_of_definition(*definition) for definition in definitions)
            if found is not None:
                return found
        methods = [s for s in class_node.body if isinstance(s, _FUNCTION_NODES) and [*s.args.posonlyargs, *s.args.args]]
        return self._first(
            [
                *(self._put_into_self_by(file, node) for node in ast.walk(class_node)),
                *(self._put_through_parameter(file, m, [*m.args.posonlyargs, *m.args.args][0]) for m in methods),
            ]
        )

    def _finalizer_may_be_set_by(self) -> str | None:
        """Code of the workspace that may give a class `__del__` other than by `def` in its body: by assignment, `setattr`,
        `type()`, or a name or key that is computed."""
        if not hasattr(self, "_finalizer_setter"):
            self._finalizer_setter = next(
                (f"{_text(node)} in {file.path}" for file in self.context.workspace.files.values()
                 for node in ast.walk(file.tree) if _may_set_a_finalizer(node)),
                None,
            )  # fmt: skip
        return self._finalizer_setter

    def _standard_base_with_a_finalizer(self, file: SourceFile, class_node: ast.ClassDef, seen: set[int]) -> str | None:
        """A class of Python among the bases, also through classes of the workspace, that has `__del__`."""
        seen.add(id(class_node))
        for base in class_node.bases:
            base = base.value if isinstance(base, ast.Subscript) else base
            origin = origin_of_expression(self.context, file, base)
            is_plain = origin is not None and origin.kind is SymbolKind.EXTERNAL and _of_path(origin, _CALLEES_WITH_A_PLAIN_RESULT)
            if origin is not None and (origin.kind is SymbolKind.BUILTIN or is_plain):
                if class_has_a_finalizer(origin):
                    return origin.name if origin.kind is SymbolKind.BUILTIN else f"{origin.module}.{origin.name}"
            for base_file, definition in self._definitions(file, base):
                if isinstance(definition, ast.ClassDef) and id(definition) not in seen:
                    found = self._standard_base_with_a_finalizer(base_file, definition, seen)
                    if found is not None:
                        return found
        return None

    def _put_into_self_by(self, file: SourceFile, node: ast.AST) -> Noticeable | None:
        if isinstance(node, ast.keyword) and node.arg == "default_factory":  # of a field of a dataclass
            return self._result_of_callee(file, node.value, None)
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            is_to_self = any(_is_reached_from_self(inner) for target in targets for inner in ast.walk(target))
            return self.value(file, node.value) if is_to_self and node.value is not None else None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _METHODS_PUTTING_IN_AN_ITEM:
            if _is_reached_from_self(node.func.value):
                return self._any(file, [*node.args, *(keyword.value for keyword in node.keywords)])
        return None


def _arguments_given_back(method: str, call: ast.Call | None) -> list[ast.expr]:
    """The arguments that the method may give back, or hold in what it gives: all of them, unless it is a method of the
    containers of Python, whose arguments that can come back are known (see methods_of_containers.py)."""
    if call is None:
        return []
    keywords = [keyword.value for keyword in call.keywords]
    positions = arguments_given_back(method) if is_method_of_a_container(method) else None
    if positions is None or any(isinstance(argument, ast.Starred) for argument in call.args):
        return [*call.args, *keywords]
    return [argument for i, argument in enumerate(call.args) if i in positions] + keywords


def _names_bound_in_the_body_of(class_node: ast.ClassDef) -> set[str]:
    names = set()
    for node in _nodes_of_its_scope(class_node):
        if isinstance(node, (*_FUNCTION_NODES, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(node, ast.alias):
            names.add(node.asname or node.name.partition(".")[0])
    return names


def _may_set_a_finalizer(node: ast.AST) -> bool:
    """`__del__` spelled anywhere but in `def __del__`, which counts for its own class, and the calls and subscripts that
    can set an attribute or a name of a class body by a name that is computed."""
    if isinstance(node, ast.Constant):
        return node.value == "__del__"
    if isinstance(node, ast.Attribute):
        return node.attr == "__del__" and not isinstance(node.ctx, ast.Load)
    if isinstance(node, ast.Name):
        return node.id == "__del__" and not isinstance(node.ctx, ast.Load)
    if isinstance(node, ast.alias):
        return node.asname == "__del__"
    if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load):
        return isinstance(node.value, ast.Call) and _text(node.value.func) in ("locals", "vars") and not _is_text(node.slice)
    if not isinstance(node, ast.Call):
        return False
    callee = _text(node.func).rpartition(".")[2]
    if callee in ("setattr", "__setattr__"):
        return len(node.args) < 2 or not _is_text(node.args[1 if callee == "setattr" else -2])
    if callee in ("type", "new_class", "make_dataclass") and len(node.args) + len(node.keywords) > 1:
        namespace = node.args[2] if len(node.args) > 2 else None
        return not (isinstance(namespace, ast.Dict) and all(key is not None and _is_text(key) for key in namespace.keys))
    return False


def _is_text(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


@functools.cache
def class_has_a_finalizer(origin: Symbol) -> bool:
    """Whether the class of Python that the symbol names has `__del__`, as the running Python has it."""
    found = standard_object(origin)
    return isinstance(found, type) and any("__del__" in vars(kind) for kind in found.__mro__ if kind is not object)


def is_class_whose_objects_do_something_when_freed(origin: Symbol) -> bool:
    """A class of Python with `__del__`, other than those whose `__del__` only frees memory when nothing overrides their
    methods."""
    return class_has_a_finalizer(origin) and standard_object(origin) not in _CLASSES_WHOSE_FINALIZER_ONLY_FREES_MEMORY


def _names_of_special_methods(operation: str) -> set[str]:
    return {f"__{prefix}{operation}__" for prefix in ("", "r", "i")} if operation else set()


def _is_reached_from_self(node: ast.AST) -> bool:
    return isinstance(node, ast.Attribute) and _text(node.value) == "self"


def _nodes_of_its_scope(function: ast.AST) -> Iterable[ast.AST]:
    pending: list[ast.AST] = list(ast.iter_child_nodes(function))
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, _SCOPES_OF_THEIR_OWN):
            pending.extend(ast.iter_child_nodes(node))


def _of_path(origin: Symbol, paths: Iterable[str]) -> str | None:
    """The path that names the object, or the module or class that holds it."""
    parts = [*origin.module.split("."), *(origin.name.split(".") if origin.name else [])]
    return next((p for p in (".".join(parts[:n]) for n in range(1, len(parts) + 1)) if p in paths), None)


def _text(node: ast.AST) -> str:
    text = ast.unparse(node)
    return text if len(text) <= 60 else f"{text[:57]}..."
