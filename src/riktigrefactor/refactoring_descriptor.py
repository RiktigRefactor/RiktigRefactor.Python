"""What the command line, batch mode, and the tests need to know about one refactoring.

Each refactoring module declares one `DESCRIPTOR`; riktigrefactor.refactorings lists them all.
A refactoring is experimental until it meets "Experimental refactorings" in the specification's correctness-and-refusal-principles.md, and the
command line and batch mode refuse it unless the caller accepts that; the refactoring functions themselves do not.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from riktigrefactor.protocol import Location, Position, Reason, RefusalCodes, Result
from riktigrefactor.workspace import Workspace

_POSITION = re.compile(r"^(\d+):(\d+)$")
_RANGE = re.compile(r"^(\d+):(\d+)-(\d+):(\d+)$")


class UsageError(Exception):
    """A command line that riktig-py cannot run."""


def parse_position(text: str) -> Position:
    match = _POSITION.match(text)
    if match is None:
        raise UsageError(
            f"{text!r} is not a position; write LINE:COLUMN, such as 12:5."
        )
    return Position(int(match.group(1)), int(match.group(2)))


def parse_range(text: str) -> tuple[Position, Position]:
    match = _RANGE.match(text)
    if match is None:
        raise UsageError(
            f"{text!r} is not a range; write LINE:COLUMN-LINE:COLUMN, such as 12:5-14:20."
        )
    line1, column1, line2, column2 = (int(group) for group in match.groups())
    return Position(line1, column1), Position(line2, column2)


@dataclass(frozen=True)
class AtCursor:
    """The refactoring reads only the start of its location: `--at` on the command line."""


@dataclass(frozen=True)
class OverRange:
    """The refactoring reads a range: `--range` on the command line."""

    what_the_range_holds: str
    """Such as "the literal", for the help of `--range`."""


def _no_command_line_options(command: argparse.ArgumentParser) -> None:
    pass


@dataclass(frozen=True)
class RefactoringDescriptor:
    name: str
    """The protocol's `refactoring`, which is also the command-line subcommand, such as `extract-iife`."""
    help: str
    location_kind: AtCursor | OverRange
    request_class: type
    run: Callable[[Any, Workspace], Result]
    request_from_options: Callable[[Location, dict[str, Any]], Any] | None = None
    """Builds the request from a protocol location and options, raising `ValueError` for a missing or malformed option;
    None when the request holds only the location."""
    add_command_line_options: Callable[[argparse.ArgumentParser], None] = (
        _no_command_line_options
    )
    request_from_command_line: Callable[[Location, argparse.Namespace], Any] | None = (
        None
    )
    """Builds the request from the command line's location and arguments, raising `UsageError` for a malformed one;
    None when the request holds only the location."""
    is_experimental: bool = True

    def experimental_refusal_reason(self, location: Location | None = None) -> Reason:
        return Reason(
            RefusalCodes.EXPERIMENTAL_REFACTORING,
            f"{self.name} is experimental: it might change behavior in cases that nobody has found yet.",
            location,
            "Pass --experimental to run it anyway, and check its result.",
        )

    def request_from_protocol(self, location: Location, options: dict[str, Any]) -> Any:
        if self.request_from_options is None:
            return self._request_at(location)
        return self.request_from_options(location, options)

    def request_from_arguments(
        self, location: Location, arguments: argparse.Namespace
    ) -> Any:
        if self.request_from_command_line is None:
            return self._request_at(location)
        return self.request_from_command_line(location, arguments)

    def _request_at(self, location: Location) -> Any:
        if isinstance(self.location_kind, OverRange):
            return self.request_class(
                location.file, location.start, location.end, location.selection_pattern
            )
        return self.request_class(
            location.file, location.start, location.selection_pattern
        )


def required_name(options: dict[str, Any], option: str) -> str:
    """Raises `ValueError` when the option is missing or not a string."""
    value = options.get(option)
    if not isinstance(value, str):
        raise ValueError(f'the option "{option}" is needed.')
    return value
