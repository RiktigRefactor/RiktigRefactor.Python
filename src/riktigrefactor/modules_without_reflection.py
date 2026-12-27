"""The modules of the standard library that Rename of a method accepts, beside those in reflection.py, and why.

A module is harmless when it gives the program no class, function, frame, or module that the program did not give it. Which
names a module looks up on an object that it gets is another question, which names_looked_up.py answers: a call that is not
in its table counts as looking up any name.

A person has read the source of each module in Python 3.5 to 3.15. tests/test_modules_without_reflection.py fails when a
version has a module that is in neither table, or uses `getattr`, `exec`, `inspect` and the like where it was not read.
"""

from __future__ import annotations

_READS_OR_WRITES_FILES = "reads and writes data of files, and gives text, numbers, and objects of its own classes"
_TALKS_TO_A_SERVER = (
    "exchanges text and bytes, and gives those and objects of its own classes"
)
_DESCRIBES_SOURCE_TEXT = "gives names and numbers that it finds in source text or bytecode, not what they name"
_OF_THE_SYSTEM = "calls the operating system, and gives numbers, text, and named tuples, as `os` does"

HARMLESS_MODULES: dict[str, str] = {
    "aifc": _READS_OR_WRITES_FILES,
    "asynchat": "calls the methods that its own classes define; a class that is based on one is refused for its base",
    "asyncore": "as asynchat; it looks at a traceback only to print where the error was",
    "audioop": _READS_OR_WRITES_FILES,
    "binhex": _READS_OR_WRITES_FILES,
    "cgi": "parses requests; its test function runs a fixed text, and prints a traceback",
    "chunk": _READS_OR_WRITES_FILES,
    "compileall": "writes bytecode files, and runs none of them",
    "crypt": "gives text; it makes its own constants with `globals`",
    "dbm": "stores bytes; it imports its own submodules by their names",
    "dummy_threading": "is `threading` without threads; `settrace` and `setprofile` are refused by their names",
    "encodings": "imports its own submodules by the name of a codec",
    "faulthandler": "writes where each thread is to a file, and gives nothing",
    "formatter": "calls the methods of a writer, whose names it spells",
    "genericpath": "is a part of `os.path`",
    "imghdr": _READS_OR_WRITES_FILES,
    "macpath": "is `os.path` of another system",
    "macurl2path": "converts paths",
    "mailcap": _READS_OR_WRITES_FILES,
    "msilib": "makes installers from its own tables, which it reads by their names",
    "nis": _OF_THE_SYSTEM,
    "nntplib": _TALKS_TO_A_SERVER,
    "nt": _OF_THE_SYSTEM,
    "nturl2path": "converts paths",
    "opcode": _DESCRIBES_SOURCE_TEXT,
    "ossaudiodev": _OF_THE_SYSTEM,
    "pipes": "runs commands of a shell",
    "posix": _OF_THE_SYSTEM,
    "pty": "starts a process, and copies bytes with the functions that it gets",
    "py_compile": "writes a bytecode file, and does not run it",
    "pyclbr": _DESCRIBES_SOURCE_TEXT,
    "pydoc_data": "holds text",
    "pyexpat": "calls the handlers that the program sets, with text",
    "smtpd": "looks for `smtp_` methods on its own channel; a class that is based on it is refused for its base",
    "sndhdr": _READS_OR_WRITES_FILES,
    "spwd": _OF_THE_SYSTEM,
    "sre_compile": "is a part of `re`",
    "sre_constants": "is a part of `re`",
    "sre_parse": "is a part of `re`",
    "sunau": _READS_OR_WRITES_FILES,
    "symbol": _DESCRIBES_SOURCE_TEXT,
    "symtable": _DESCRIBES_SOURCE_TEXT,
    "tabnanny": _DESCRIBES_SOURCE_TEXT,
    "telnetlib": _TALKS_TO_A_SERVER,
    "this": "prints a poem",
    "tkinter": "calls the functions that it gets; it reads attributes by name only of its own widgets and of Tcl, and "
    "`exec` runs the profile in the home directory, which is not of the program",
    "turtle": "makes functions of its own methods with `exec`, and calls the functions that it gets",
    "uu": _READS_OR_WRITES_FILES,
    "venv": "makes a directory; it calls its own methods for each kind of version control",
    "wsgiref": "calls the application that it gets, and looks only for names of files and iterators",
    "xdrlib": _READS_OR_WRITES_FILES,
    "xmlrpc": "`xmlrpc.client` sends and gives numbers, text, lists, and dicts; `xmlrpc.server`, which finds methods "
    "by the names that a client sends, is refused",
    "zipapp": _READS_OR_WRITES_FILES,
}

_PREDICATES_OF_INSPECT = """
    isabstract isasyncgen isasyncgenfunction isawaitable isbuiltin isclass iscode iscoroutine iscoroutinefunction
    isdatadescriptor isframe isfunction isgenerator isgeneratorfunction isgetsetdescriptor ismemberdescriptor ismethod
    ismethoddescriptor ismodule isroutine istraceback
    """
_NAMES_OF_BUILTINS = """
    ArithmeticError AssertionError AttributeError BaseException BlockingIOError BrokenPipeError BufferError
    BytesWarning ChildProcessError ConnectionAbortedError ConnectionError ConnectionRefusedError ConnectionResetError
    DeprecationWarning EOFError Ellipsis EnvironmentError Exception False FileExistsError FileNotFoundError
    FloatingPointError FutureWarning GeneratorExit IOError ImportError ImportWarning IndentationError IndexError
    InterruptedError IsADirectoryError KeyError KeyboardInterrupt LookupError MemoryError ModuleNotFoundError NameError
    None NotADirectoryError NotImplemented NotImplementedError OSError OverflowError PendingDeprecationWarning
    PermissionError ProcessLookupError RecursionError ReferenceError ResourceWarning RuntimeError RuntimeWarning
    StopAsyncIteration StopIteration SyntaxError SyntaxWarning SystemError SystemExit TabError TimeoutError True
    TypeError UnboundLocalError UnicodeDecodeError UnicodeEncodeError UnicodeError UnicodeTranslateError
    UnicodeWarning UserWarning ValueError Warning ZeroDivisionError abs all any ascii bin bool bytearray bytes callable
    chr complex dict divmod enumerate filter float format frozenset hash hex id input int isinstance issubclass iter len
    list map max min next object oct open ord pow print range repr reversed round set slice sorted str sum tuple zip
    """

HARMLESS_NAMES_OF_MODULES: dict[str, str] = {
    "builtins": _NAMES_OF_BUILTINS,
    "gc": "collect disable enable freeze get_count get_debug get_stats get_threshold isenabled set_threshold unfreeze",
    "importlib": "invalidate_caches metadata resources",
    "importlib.metadata": "PackageNotFoundError files metadata packages_distributions requires version",
    "importlib.resources": "as_file contents files is_resource open_binary open_text path read_binary read_text",
    "inspect": f"{_PREDICATES_OF_INSPECT} Parameter Signature cleandoc getmodulename signature",
    "pickle": "DEFAULT_PROTOCOL HIGHEST_PROTOCOL PickleError PicklingError UnpicklingError dump dumps",
    "pkgutil": "extend_path get_data",
    "timeit": "default_timer",
}
"""Of modules whose other names count as reflection: `inspect.getmembers` gives functions, and `pickle.loads` and
`EntryPoint.load` of `importlib.metadata` give classes. What these give is text, numbers, bytes, paths, and `Signature`,
whose annotations count where type hints are trusted."""

TYPES_THAT_ARE_HARMLESS_IN_A_TEST = frozenset(
    ["CodeType", "FunctionType", "LambdaType", "MethodType"]
)
"""Of `types`: calling one makes a function of another, or gives it another object, but `isinstance` does not."""
