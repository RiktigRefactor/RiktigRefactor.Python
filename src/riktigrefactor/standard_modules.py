"""Modules of the standard library that an import finds before any file of the workspace."""

MODULES_FOUND_BEFORE_ANY_FILE = frozenset(
    """
    __hello__ __hello_alias__ __hello_only__ __phello__ __phello_alias__ _abc _ast _asyncio _bisect _blake2 _bz2 _codecs
    _codecs_cn _codecs_hk _codecs_iso2022 _codecs_jp _codecs_kr _codecs_tw _collections _collections_abc _contextvars _csv
    _ctypes _curses _curses_panel _datetime _dbm _decimal _elementtree _frozen_importlib _frozen_importlib_external _functools
    _gdbm _hashlib _heapq _hmac _imp _interpchannels _interpqueues _interpreters _io _json _locale _lsprof _lzma _math_integer
    _md5 _multibytecodec _multiprocessing _opcode _operator _overlapped _pickle _posixshmem _posixsubprocess _queue _random
    _remote_debugging _scproxy _sha1 _sha2 _sha3 _signal _sitebuiltins _socket _sqlite3 _sre _ssl _stat _statistics _string
    _struct _suggestions _symtable _sysconfig _testinternalcapi _thread _tkinter _tokenize _tracemalloc _types _typing _uuid
    _warnings _weakref _winapi _wmi _xxtestfuzz _zoneinfo _zstd abc array atexit binascii builtins cmath codecs encodings errno
    faulthandler fcntl gc genericpath grp importlib io itertools linecache marshal math mmap msvcrt nt ntpath os posix posixpath
    pwd pyexpat readline resource runpy select site stat sys syslog termios time unicodedata winreg winsound xxsubtype zipimport
    zlib
    """.split()
)
"""They are built into the interpreter, or frozen, or imported at its start, on Windows, Linux or macOS, in some build
of Python: some have every extension module built in. Where one is not, an import means the file. The tool takes such a file
to have no module name, so it refuses where an import may reach it.
tests/test_standard_modules.py checks the running Python."""
