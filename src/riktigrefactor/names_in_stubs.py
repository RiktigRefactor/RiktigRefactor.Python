"""Stub files (`.pyi`), which declare the names of a module for type checkers, and which no refactoring changes yet.

A name that changes only in the module leaves its stub wrong: `stubtest` fails, and type checkers use the old name.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from riktigrefactor.protocol import Location, Position
from riktigrefactor.source_files import (
    STUB_SUFFIX,
    files_under,
    names_the_path_may_be_imported_as,
)

_SUFFIX_OF_A_STUB_PACKAGE = "-stubs"
_WORD = re.compile(r"\w+")


@dataclass(frozen=True)
class StubFile:
    path: str
    text: str
    words: frozenset[str]

    def is_for(self, path: str) -> bool:
        """Whether it may be the stub of the Python file: one may be imported by a name of the other."""
        described = self.path.replace(f"{_SUFFIX_OF_A_STUB_PACKAGE}/", "/")
        return not names_the_path_may_be_imported_as(described).isdisjoint(
            names_the_path_may_be_imported_as(path)
        )

    def location_of(self, name: str) -> Location:
        spelled = re.compile(rf"\b{re.escape(name)}\b")
        for number, line in enumerate(self.text.splitlines(), 1):
            found = spelled.search(line)
            if found is not None:
                return Location(
                    self.path,
                    Position(number, found.start() + 1),
                    Position(number, found.end() + 1),
                )
        return Location(self.path, Position(1, 1), Position(1, 1))


def stub_files_in(root: Path) -> list[StubFile]:
    found = []
    for path in sorted(files_under(root)):
        if path.suffix.lower() == STUB_SUFFIX:
            text = path.read_text(encoding="utf-8", errors="replace")
            words = frozenset(_WORD.findall(text))
            found.append(StubFile(path.relative_to(root).as_posix(), text, words))
    return found


def stub_declaring(
    stubs: Iterable[StubFile], name: str, path: str, is_global: bool
) -> StubFile | None:
    """A stub that may declare the name of the Python file, or, for a global, use it from another module."""
    module = names_the_path_may_be_imported_as(path)
    last_names = {one.rpartition(".")[2] for one in module}
    for stub in stubs:
        if name in stub.words and (
            stub.is_for(path) or (is_global and not last_names.isdisjoint(stub.words))
        ):
            return stub
    return None
