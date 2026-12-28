"""Reads and writes the files of attacks in `programs/`; docs/corpus.md describes the format."""

from __future__ import annotations

import codecs
import shlex
from collections.abc import Sequence
from pathlib import Path

PROGRAM = "#### "
FILE = "--- "
ESCAPED = " (escaped)"
ATTACK = "> "
ACTION = ">> "
LIMITATION = "  limitation: "
ENTRY = ": entry "
FLAGS = ": flags "
MINIMUM_PYTHON = ": python "
OWN_PROCESS = ": own process"
NEWLINE_IN_AN_ARGUMENT = "\u2424"
PROGRAMS = Path(__file__).resolve().parent / "programs"


class Attack:
    """One use of a refactoring on a program."""

    def __init__(self, arguments: Sequence[str]) -> None:
        self.arguments = list(arguments)
        """Those of the command line, without the workspace, and without the file when it is `main.py`."""
        self.batched_requests: list[str] = []
        """For `batch`: its requests, as JSON."""
        self.limitation: str | None = None
        """Which documented limitation makes the program behave differently."""

    def __str__(self) -> str:
        command = " ".join(shlex.quote(argument) for argument in self.arguments)
        command = command.replace("\n", NEWLINE_IN_AN_ARGUMENT)
        return "\n".join(
            [ATTACK + command, *map(ACTION.__add__, self.batched_requests)]
        )


class Program:
    def __init__(self, name: str) -> None:
        self.name = name
        self.attacks: list[Attack] = []
        self.files: dict[str, bytes] = {}
        self.entry = "main.py"
        self.python_flags: list[str] = []
        self.minimum_python = (3, 5)
        self.needs_own_process = False
        """It behaves differently in a process that ran something else before, even in a fork of one."""


def read_programs(path: Path) -> list[Program]:
    programs: list[Program] = []
    file_lines: list[str] | None = None
    """The lines of the file being read; None in the header of a program."""
    contents: list[tuple[Program, str, list[str]]] = []
    for line in path.read_bytes().decode("utf-8").split("\n")[:-1]:
        if line.startswith(PROGRAM):
            programs.append(Program(line[len(PROGRAM) :]))
            file_lines = None
        elif line.startswith(FILE):
            file_lines = []
            contents.append((programs[-1], line[len(FILE) :], file_lines))
        elif file_lines is not None:
            file_lines.append(line)
        else:
            _read_header_line(line, programs[-1])
    for program, name, lines in contents:
        if name.endswith(ESCAPED):
            content = b"".join(codecs.escape_decode(line)[0] for line in lines)
            program.files[name[: -len(ESCAPED)]] = content
        else:
            text = "".join(line + "\n" for line in lines)
            program.files[name] = text.encode("utf-8")
    return programs


def _read_header_line(line: str, program: Program) -> None:
    if line.startswith(ACTION):
        program.attacks[-1].batched_requests.append(line[len(ACTION) :])
    elif line.startswith(ATTACK):
        command = line[len(ATTACK) :].replace(NEWLINE_IN_AN_ARGUMENT, "\n")
        program.attacks.append(Attack(shlex.split(command)))
    elif line.startswith(LIMITATION):
        program.attacks[-1].limitation = line[len(LIMITATION) :]
    elif line.startswith(ENTRY):
        program.entry = line[len(ENTRY) :]
    elif line.startswith(FLAGS):
        program.python_flags = shlex.split(line[len(FLAGS) :])
    elif line.startswith(MINIMUM_PYTHON):
        major, minor = line[len(MINIMUM_PYTHON) :].split(".")
        program.minimum_python = (int(major), int(minor))
    elif line == OWN_PROCESS:
        program.needs_own_process = True
    else:
        raise ValueError(f"{program.name}: cannot read {line!r}")


def write_programs(path: Path, programs: Sequence[Program]) -> None:
    path.write_bytes("".join(map(text_of_program, programs)).encode("utf-8"))


def text_of_program(program: Program) -> str:
    header = [PROGRAM + program.name]
    if program.entry != "main.py":
        header.append(ENTRY + program.entry)
    if program.python_flags:
        header.append(FLAGS + " ".join(program.python_flags))
    if program.minimum_python > (3, 5):
        header.append(MINIMUM_PYTHON + "{}.{}".format(*program.minimum_python))
    if program.needs_own_process:
        header.append(OWN_PROCESS)
    for attack in program.attacks:
        header.append(str(attack))
        if attack.limitation is not None:
            header.append(LIMITATION + attack.limitation)
    files = [_text_of_file(name, program.files[name]) for name in program.files]
    return "\n".join(header) + "\n" + "".join(files)


def _text_of_file(name: str, content: bytes) -> str:
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        text = "\r"
    has_whole_lines = text == "" or text.endswith("\n")
    has_no_marker = not any(
        line.startswith((PROGRAM, FILE)) for line in text.split("\n")
    )
    if has_whole_lines and has_no_marker and "\r" not in text and text[:1] != "\ufeff":
        return FILE + name + "\n" + text
    lines = "".join(map(_escaped_line, content.splitlines(True)))
    return FILE + name + ESCAPED + "\n" + lines


def _escaped_line(line: bytes) -> str:
    escaped = codecs.escape_encode(line)[0].decode("ascii")
    if escaped.startswith((PROGRAM, FILE)):
        escaped = f"\\x{line[0]:02x}" + escaped[1:]
    return escaped + "\n"
