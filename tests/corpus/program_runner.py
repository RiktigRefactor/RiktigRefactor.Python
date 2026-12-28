"""Runs programs, quickly: each in a fork of a process that has already started Python and imported what most need."""

from __future__ import annotations

import atexit
import importlib
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path

TIME_LIMIT = 10
"""Seconds; a program takes milliseconds."""
MOST_OUTPUT = 20_000_000
IMPORTED_BEFORE = (
    "abc",
    "ast",
    "asyncio",
    "collections",
    "contextlib",
    "copy",
    "dataclasses",
    "enum",
    "functools",
    "inspect",
    "io",
    "itertools",
    "operator",
    "random",
    "re",
    "traceback",
    "types",
    "typing",
    "unittest",
)
TIMED_OUT = "no end"


class Outcome:
    """What anyone can see of a run: what it prints, its exit code, and the type of the exception that ended it."""

    def __init__(self, printed: str, exit_code: int | str, exception: str) -> None:
        self.printed = printed
        self.exit_code = exit_code
        self.exception = exception

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Outcome) and vars(self) == vars(other)

    def __hash__(self) -> int:
        return hash(self.printed)

    def __str__(self) -> str:
        end = f"exit code {self.exit_code} {self.exception}".rstrip()
        return f"{self.printed}[{end}]"


def _outcome(printed: bytes, errors: bytes, exit_code: int | str) -> Outcome:
    exception = ""
    lines = errors.decode("utf-8", "replace").strip().split("\n")
    if exit_code != 0:
        exception = lines[-1].split(":")[0]
    return Outcome(printed.decode("utf-8", "replace"), exit_code, exception)


def write_files(directory: Path, files: Mapping[str, bytes]) -> None:
    """Makes these the only files of the directory."""
    for entry in list(directory.iterdir()):
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(str(entry))
        else:
            entry.unlink()
    for name, content in files.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def run_in_its_own_process(
    directory: Path, entry: str, flags: Sequence[str] = (), python: str | None = None
) -> Outcome:
    try:
        run = subprocess.run(  # noqa: UP022 (Python 3.5 has no capture_output)
            [python or sys.executable, *flags, entry],
            cwd=str(directory),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=TIME_LIMIT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return Outcome("", TIMED_OUT, "")
    return _outcome(run.stdout, run.stderr, run.returncode)


class ForkingRunner:
    """Runs programs in forks of one process, which starts when this is made: before anything imports the tool."""

    def __init__(self, scratch: Path) -> None:
        self._printed = scratch / "printed"
        self._errors = scratch / "errors"
        requests, self._requests = os.pipe()
        self._replies, replies = os.pipe()
        if os.fork() == 0:
            os.close(self._requests)
            os.close(self._replies)
            _serve(requests, replies)
            os._exit(0)
        os.close(requests)
        os.close(replies)
        self._reader = os.fdopen(self._replies, "r")

    def run(self, directory: Path, entry: str) -> Outcome:
        request = [str(directory), entry, str(self._printed), str(self._errors)]
        os.write(self._requests, (json.dumps(request) + "\n").encode("ascii"))
        exit_code = json.loads(self._reader.readline())
        if exit_code == TIMED_OUT:
            return Outcome("", TIMED_OUT, "")
        return _outcome(
            self._printed.read_bytes(), self._errors.read_bytes(), exit_code
        )


def _serve(requests: int, replies: int) -> None:
    # Otherwise the first program to end would delete the temporary directory of the process that this is a fork of.
    atexit._clear()
    for name in IMPORTED_BEFORE:
        try:
            importlib.import_module(name)
        except ImportError:
            assert name == "dataclasses"
    for line in os.fdopen(requests, "r"):
        directory, entry, printed, errors = json.loads(line)
        child = os.fork()
        if child == 0:
            os.close(replies)
            _run_as_a_new_process(directory, entry, printed, errors)
        os.write(replies, (json.dumps(_exit_code_of(child)) + "\n").encode("ascii"))


class _TooLongError(Exception):
    pass


def _raise_too_long(*_: object) -> None:
    raise _TooLongError


def _exit_code_of(child: int) -> int | str:
    signal.signal(signal.SIGALRM, _raise_too_long)
    signal.alarm(TIME_LIMIT)
    try:
        status = os.waitpid(child, 0)[1]
    except _TooLongError:
        os.killpg(child, signal.SIGKILL)
        os.waitpid(child, 0)
        return TIMED_OUT
    finally:
        signal.alarm(0)
    return -os.WTERMSIG(status) if os.WIFSIGNALED(status) else os.WEXITSTATUS(status)


def _run_as_a_new_process(
    directory: str, entry: str, printed: str, errors: str
) -> None:
    """Does what `python ENTRY` does, as far as a program can easily see."""
    exit_code = 1
    try:
        os.setsid()
        signal.signal(signal.SIGALRM, signal.SIG_DFL)
        resource.setrlimit(resource.RLIMIT_FSIZE, (MOST_OUTPUT, MOST_OUTPUT))
        os.chdir(directory)
        for number, path in enumerate((os.devnull, printed, errors)):
            mode = os.O_RDONLY if number == 0 else os.O_WRONLY
            opened = os.open(path, mode | os.O_CREAT | os.O_TRUNC, 0o600)
            os.dup2(opened, number)
            os.close(opened)
        sys.stdout = sys.__stdout__ = _standard_stream(1, "strict")
        sys.stderr = sys.__stderr__ = _standard_stream(2, "backslashreplace")
        exit_code = _run_as_main(directory, entry)
        threading._shutdown()
        atexit._run_exitfuncs()
        sys.stdout.flush()
        sys.stderr.flush()
    finally:
        os._exit(exit_code & 0xFF)


def _standard_stream(number: int, errors: str):
    is_for_errors = number == 2
    return open(
        number,
        "w",
        buffering=1 if is_for_errors else -1,
        encoding="utf-8",
        errors=errors,
        closefd=False,
    )


def _run_as_main(directory: str, entry: str) -> int:
    sys.argv = [entry]
    sys.path[0] = str(Path(directory, entry).parent)
    for found in Path(sys.path[0]).iterdir():
        # A program can have a file with the name of a module that this process imported.
        sys.modules.pop(found.stem, None)
    main = type(sys)("__main__")
    main.__file__ = str(Path(directory, entry))
    sys.modules["__main__"] = main
    try:
        source = Path(entry).read_bytes()
        code = compile(source, main.__file__, "exec", dont_inherit=True)
        exec(code, main.__dict__)
    except SystemExit as end:
        if end.code is None or isinstance(end.code, int):
            return end.code or 0
        print(end.code, file=sys.stderr)
        return 1
    except BaseException:
        sys.excepthook(*sys.exc_info())
        return 1
    return 0
