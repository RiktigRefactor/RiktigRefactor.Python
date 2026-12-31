"""Names that Python and its standard library look up by convention on any object that they get.

tests/test_names_looked_up.py derives the tables from the running Python, by reading the source and by running the calls
with an object that records what is looked up on it.
"""

from __future__ import annotations

from collections.abc import Iterable

from riktigrefactor.probe_client import version_that_decides

_VERSION = version_that_decides("names")

NAMES_THE_LANGUAGE_LOOKS_UP = frozenset(
    [
        "close",
        "fileno",
        "flush",
        "isatty",
        "keys",
        "read",
        "readinto",
        "readline",
        "seek",
        "send",
        "tell",
        "throw",
        "write",
        *(["items"] if _VERSION < (3, 6) else []),
    ]
)
"""What the syntax, the builtins, and the methods of builtin types look up: those of mappings in `**x`, `{**x}`, and
`dict(x)`, of generators in `yield from x`, and of files in `print(file=x)` and for `sys.stdout`."""

NAMES_A_MAPPING_PATTERN_LOOKS_UP = frozenset({"get"})
"""On an object of a class that is registered as a mapping, as in `Mapping.register(Settings)`; beside `keys`."""

NAMES_CHECKED_BY_TYPES: dict[str, str] = {
    "AsyncGenerator": "aclose asend athrow",
    "Coroutine": "close send throw",
    "ErrorStream": "flush write writelines",
    "Generator": "close send throw",
    "InputStream": "read readline readlines",
    "PackageMetadata": "get get_all json",
    "PathInfo": "exists is_dir is_file is_symlink",
    "Reader": "read",
    "SimplePath": "exists joinpath parent read_bytes read_text",
    "Traversable": "is_dir is_file iterdir joinpath name open read_bytes read_text",
    "Writer": "write",
    "_CoroutineABC": "close send throw",
    "_G_base": "close send throw",
    "_PathParser": "altsep normcase sep split splitext",
    "_Readable": "read",
}
"""What `isinstance`, `issubclass`, and class patterns with the abstract classes and protocols of the standard library look for.

A protocol that is not runtime-checkable is included, because a runtime-checkable one can inherit its members."""

ANY_NAME = "*"
"""Stands for a call that can look up names that are not known."""

NAMES_LOOKED_UP_BY_CALLS: dict[str, str] = {
    "abc": "",
    "asyncio.create_task": "",
    "asyncio.ensure_future": "",
    "asyncio.gather": "",
    "asyncio.run": "",
    "asyncio.shield": "",
    "asyncio.wait_for": "",
    "base64": "",
    "base64.a85decode": "append clear endswith startswith",
    "base64.a85encode": "append",
    "base64.b16decode": "translate upper",
    "base64.b16encode": "upper",
    "base64.b32decode": "maketrans rstrip to_bytes translate upper",
    "base64.b32hexdecode": "rstrip to_bytes translate upper",
    "base64.b64decode": "maketrans translate",
    "base64.b64encode": "maketrans translate",
    "base64.b85decode": "append",
    "base64.encodebytes": "append",
    "base64.standard_b64decode": "translate",
    "base64.standard_b64encode": "translate",
    "base64.urlsafe_b64decode": "translate",
    "base64.urlsafe_b64encode": "translate",
    "base64.z85decode": "append translate",
    "base64.z85encode": "translate",
    "binascii": "",
    "bisect": "",
    "bisect.insort": "insert",
    "bisect.insort_left": "insert",
    "bisect.insort_right": "insert",
    "collections": "",
    "collections.OrderedDict": "items",
    "contextlib": "",
    "contextlib.aclosing": "aclose",
    "contextlib.asynccontextmanager": "aclose athrow",
    "contextlib.contextmanager": "aclose athrow",
    "contextlib.redirect_stderr": "*",
    "contextlib.redirect_stdout": "*",
    "contextlib.suppress": "split",
    "copy": "",
    "copy.copy": "append copy get update",
    "copy.deepcopy": "append get update",
    "dataclasses": "",
    "dataclasses.asdict": "_field_type append get items name update values",
    "dataclasses.astuple": "_field_type append get name update values",
    "dataclasses.fields": "_field_type values",
    "dataclasses.replace": "_field_type default init name pop startswith values",
    "datetime": "",
    "decimal.Decimal": "",
    "enum": "",
    "enum.EnumMeta": "_member_names append get items pop setdefault",
    "enum.EnumType": "_member_names append get items pop setdefault",
    "enum.global_enum_repr": "_name_",
    "enum.global_flag_repr": "_name_ _value_",
    "enum.global_str": "_name_",
    "enum.pickle_by_enum_name": "_name_",
    "enum.pickle_by_global_name": "name",
    "functools": "",
    "functools.partialmethod": "append args clear copy extend func get items keywords pop remove update",
    "functools.total_ordering": "*",
    "functools.update_wrapper": "clear get update",
    "functools.wraps": "clear get update",
    "glob": "",
    "hashlib": "",
    "hashlib.file_digest": "getbuffer readable update",
    "hashlib.new": "get",
    "hashlib.pbkdf2_hmac": "block_size copy digest digest_size get items to_bytes translate update",
    "heapq": "",
    "heapq.heappop": "pop",
    "heapq.heappop_max": "pop",
    "heapq.heappush": "append",
    "heapq.heappush_max": "append",
    "heapq.merge": "append pop",
    "heapq.nlargest": "sort",
    "heapq.nsmallest": "sort",
    "itertools": "",
    "json": "",
    "json.JSONDecodeError": "count",
    "json.dump": "iterencode",
    "json.dumps": "encode",
    "json.loads": "decode",
    "math": "",
    "os.fsdecode": "",
    "os.fsencode": "",
    "os.fspath": "",
    "os.path": "",
    "os.path.abspath": "add append endswith find lower lstrip pop replace rstrip split st_mode startswith upper",
    "os.path.basename": "add append endswith find lower lstrip replace rfind rstrip split st_mode startswith upper",
    "os.path.commonpath": "add append endswith find lower lstrip replace rstrip split st_mode startswith upper",
    "os.path.dirname": "add append endswith find lower lstrip replace rfind rstrip split st_mode startswith upper",
    "os.path.expanduser": "add append endswith find lower lstrip pw_dir replace rstrip split st_mode startswith upper",
    "os.path.expandvars": "add append endswith find group index lastindex lower lstrip replace rstrip span split st_mode startswith upper",
    "os.path.getatime": "st_atime",
    "os.path.getctime": "st_ctime",
    "os.path.getmtime": "st_mtime",
    "os.path.getsize": "st_size",
    "os.path.isabs": "add append endswith find lower lstrip replace rstrip split st_mode startswith",
    "os.path.isdevdrive": "add append find lower replace rstrip split startswith upper",
    "os.path.isdir": "st_mode",
    "os.path.isfile": "st_mode",
    "os.path.isjunction": "add append endswith find lower replace rstrip split st_reparse_tag startswith upper",
    "os.path.islink": "add append endswith find lower lstrip replace rstrip split st_mode startswith upper",
    "os.path.ismount": "add append casefold endswith extend find lower lstrip partition pop replace rfind rindex rstrip split st_dev st_ino st_mode startswith upper",
    "os.path.isreserved": "add append find intersection lower partition replace rstrip split startswith upper",
    "os.path.join": "add append endswith find lower lstrip replace rstrip split st_mode startswith upper",
    "os.path.lexists": "add append endswith find lower lstrip replace rstrip split st_mode startswith upper",
    "os.path.normcase": "lower replace",
    "os.path.normpath": "add append endswith find lower lstrip pop replace rstrip split st_mode startswith upper",
    "os.path.realpath": "add append endswith extend find lower lstrip partition pop replace rfind rindex rstrip split st_mode startswith upper",
    "os.path.relpath": "add append endswith find lower lstrip pop replace rstrip split st_mode startswith upper",
    "os.path.samefile": "st_dev st_ino",
    "os.path.sameopenfile": "st_dev st_ino",
    "os.path.samestat": "st_dev st_ino",
    "os.path.split": "add append endswith find lower lstrip replace rfind rstrip split st_mode startswith upper",
    "os.path.splitdrive": "find replace upper",
    "os.path.splitext": "endswith rfind startswith",
    "os.path.splitroot": "find replace upper",
    "os.path.splitunc": "append closed endswith find get get_source lower lstrip mode read1 readable readlines replace seekable split st_mtime st_size startswith strip writable",
    "pathlib": "",
    "pprint": "",
    "pprint.PrettyPrinter": "append",
    "pprint.pformat": "append pformat",
    "pprint.pp": "append pprint",
    "pprint.pprint": "append pprint",
    "pytest.approx": "items",
    "pytest.fixture": "",
    "pytest.mark": "",
    "pytest.param": "",
    "pytest.raises": "",
    "queue": "",
    "random.choice": "",
    "random.choices": "",
    "random.sample": "",
    "random.shuffle": "",
    "re": "",
    "re.PatternError": "count",
    "re.error": "count",
    "reprlib.repr": "",
    "string": "",
    "string.capwords": "capitalize join split",
    "struct": "",
    "sys.getrefcount": "",
    "sys.getsizeof": "",
    "textwrap": "",
    "textwrap.dedent": "isspace split",
    "textwrap.fill": "expandtabs translate",
    "textwrap.indent": "isspace splitlines strip",
    "textwrap.shorten": "split strip",
    "textwrap.wrap": "expandtabs translate",
    "time": "",
    "types": "",
    "types.DynamicClassAttribute": "overwrite_doc",
    "types.coroutine": "co_flags gi_code gi_frame gi_running gi_state gi_suspended gi_yieldfrom replace",
    "types.get_original_bases": "get",
    "types.new_class": "pop",
    "types.prepare_class": "pop",
    "typing": "",
    "typing.GenericMeta": "update",
    "typing.OrderedDict": "items",
    "typing_extensions": "",
    "uuid": "",
    "uuid.UUID": "replace strip",
    "uuid.uuid3": "bytes",
    "uuid.uuid5": "bytes",
    "weakref": "",
    "weakref.WeakKeyDictionary": "items",
    "weakref.WeakValueDictionary": "items",
}
if _VERSION < (3, 6):
    # Later versions look up much less, so these would only make the tool refuse more there.
    NAMES_LOOKED_UP_BY_CALLS.update(
        {
            "functools.partial": "args copy func keywords update",
            "functools.wraps": "clear copy get items update",
            "glob": "replace rfind",
            "os.path.splitunc": "append args closed copy endswith find func get get_source keywords lower lstrip mode read1 readable readlines replace seekable split st_mtime st_size startswith strip update writable",
        }
    )
"""For functions, classes, and whole modules, beside the names that the language looks up; the longest path counts."""

BASE_CLASSES_THAT_LOOK_UP_NOTHING_ON_THEIR_ATTRIBUTES = frozenset(
    {"unittest.TestCase", "unittest.IsolatedAsyncioTestCase"}
)
"""They use what a test keeps in `self.order`, if at all, only as the language does."""

NAMES_LOOKED_UP_BY_METHODS: dict[str, str] = {
    "assertDictContainsSubset": "items",
    "assertEndsWith": "endswith",
    "assertNotEndsWith": "endswith",
    "assertNotRegex": "end pattern search start",
    "assertNotRegexpMatches": "end pattern search start",
    "assertNotStartsWith": "startswith",
    "assertRegex": "search",
    "assertRegexpMatches": "search",
    "assertSetEqual": "difference",
    "assertStartsWith": "startswith",
    "update": "items",
}
"""For the methods of containers, loggers, and tests below; those that are not here look up nothing else."""

METHODS_PUTTING_AN_ARGUMENT_INTO_A_CONTAINER = frozenset(
    [
        "add",
        "append",
        "appendleft",
        "count",
        "discard",
        "extend",
        "extendleft",
        "fill",
        "index",
        "insert",
        "put",
        "put_nowait",
        "remove",
        "setdefault",
        "update",
    ]
)
METHODS_READING_A_CONTAINER = frozenset(
    [
        "copy",
        "get",
        "get_nowait",
        "items",
        "keys",
        "pop",
        "popitem",
        "popleft",
        "setdefault",
        "values",
    ]
)
METHODS_OF_CONTAINERS = (
    METHODS_PUTTING_AN_ARGUMENT_INTO_A_CONTAINER | METHODS_READING_A_CONTAINER
)
CLASS_METHODS_OF_BUILTINS_THAT_MAKE_A_CONTAINER = frozenset([("dict", "fromkeys")])
METHODS_LOGGING_AN_ARGUMENT = frozenset(
    ["critical", "debug", "error", "exception", "info", "log", "warning"]
)


def names_of(table: dict[str, str], path: str) -> set[str] | None:
    """What the longest entry that the dotted path starts with has; None when there is none."""
    parts = path.split(".")
    for length in range(len(parts), 0, -1):
        names = table.get(".".join(parts[:length]))
        if names is not None:
            return set(names.split())
    return None


def call_may_look_up(path: str, names: Iterable[str]) -> bool:
    """Whether the function or class of a library may look up one of the names on an object that it gets."""
    known = names_of(NAMES_LOOKED_UP_BY_CALLS, path)
    return known is None or ANY_NAME in known or not known.isdisjoint(names)


def method_may_look_up(method: str, names: Iterable[str]) -> bool:
    return not NAMES_THE_LANGUAGE_LOOKS_UP.isdisjoint(names) or not set(
        NAMES_LOOKED_UP_BY_METHODS.get(method, "").split()
    ).isdisjoint(names)
