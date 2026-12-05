"""Modules of the standard library that an import finds before any file of the workspace."""

MODULES_FOUND_BEFORE_ANY_FILE = frozenset(
    """
    __hello__ __hello_alias__ __hello_only__ __phello__ __phello_alias__ _abc _ast _bisect _blake2 _codecs _codecs_cn _codecs_hk
    _codecs_iso2022 _codecs_jp _codecs_kr _codecs_tw _collections _collections_abc _contextvars _csv _datetime _elementtree
    _frozen_importlib _frozen_importlib_external _functools _heapq _hmac _imp _interpchannels _interpqueues _interpreters _io _json
    _locale _lsprof _math_integer _md5 _multibytecodec _opcode _operator _pickle _posixsubprocess _random _sha1 _sha2 _sha3 _signal
    _sitebuiltins _socket _sre _stat _statistics _string _struct _suggestions _symtable _sysconfig _thread _tokenize _tracemalloc
    _types _typing _warnings _weakref _winapi abc array atexit binascii builtins cmath codecs encodings errno faulthandler fcntl gc
    genericpath grp importlib io itertools linecache marshal math mmap msvcrt nt ntpath os posix posixpath pwd pyexpat runpy select
    site stat sys syslog time unicodedata winreg xxsubtype zipimport zlib
    """.split()
)
"""They are built into the interpreter, or frozen, or imported at its start, on Windows or on Linux. Where one is not, an
import means the file. The tool takes such a file to have no module name, so it refuses where an import may reach it.
tests/test_standard_modules.py checks the running Python."""
