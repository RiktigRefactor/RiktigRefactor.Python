"""What the command line, batch mode, and the tests need to know about one refactoring.

Each refactoring module declares one `DESCRIPTOR`; riktigrefactor.refactorings lists them all.
A refactoring is experimental until it meets "Experimental refactorings" in the specification's correctness-and-refusal-principles.md, and the
refactoring function refuses a request without the option `experimental` (see protocol.experimental_refactoring).
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from riktigrefactor.protocol import (
    ADDITIONAL_OCCURRENCES_OPTION,
    EXPERIMENTAL_OPTION,
    GivenLocation,
    Location,
    LocationToFind,
    Position,
    Reason,
    Result,
    experimental_reason,
    true_or_false_option,
)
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
        return experimental_reason(self.name, location)

    def request_from_protocol(self, location: Location, options: dict[str, Any]) -> Any:
        """Raises `ValueError` for a missing or malformed option."""
        opts_in = true_or_false_option(options, EXPERIMENTAL_OPTION)
        if self.request_from_options is None:
            request = self._request_at(location)
        else:
            request = self.request_from_options(location, options)
        return self.opted_in(request) if opts_in else request

    def opted_in(self, request: Any) -> Any:
        """The request with the option `experimental`, which changes nothing for a refactoring that is not."""
        return replace(request, experimental=True) if self.is_experimental else request

    def request_from_arguments(
        self, location: Location, arguments: argparse.Namespace
    ) -> Any:
        if self.request_from_command_line is None:
            request = self._request_at(location)
        else:
            request = self.request_from_command_line(location, arguments)
        return self.opted_in(request) if arguments.experimental else request

    def _request_at(self, location: Location) -> Any:
        if isinstance(self.location_kind, OverRange):
            return self.request_class(
                location.file, location.start, location.end, location.selection_pattern
            )
        return self.request_class(
            location.file, location.start, location.selection_pattern
        )


def add_options_for_additional_occurrences(
    command: argparse.ArgumentParser, what: str, scope: str
) -> None:
    command.add_argument("--also", action="append", metavar="RANGE", help=what)
    command.add_argument(
        "--also-selection-pattern",
        action="append",
        metavar="REGEX",
        help="like --also, but given by a regular expression whose one group is the occurrence; may be repeated",
    )
    command.add_argument(
        "--all",
        action="store_true",
        help=f"replace every occurrence in {scope}, or refuse and name each one that cannot be replaced",
    )


def add_option_for_repeated_truth_tests(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--allow-repeated-truth-tests",
        action="store_true",
        help="name a condition such as `a < b and c < d` although the truth of an operand is then tested twice, which can "
        "change what the program does where testing it runs code",
    )


def additional_occurrences_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> tuple[GivenLocation, ...]:
    return (
        *(Location(location.file, *parse_range(text)) for text in arguments.also or ()),
        *(
            LocationToFind(location.file, pattern)
            for pattern in arguments.also_selection_pattern or ()
        ),
        *arguments.labeled_locations.get(ADDITIONAL_OCCURRENCES_OPTION, ()),
    )


def required_name(options: dict[str, Any], option: str) -> str:
    """Raises `ValueError` when the option is missing or not a string."""
    value = options.get(option)
    if not isinstance(value, str):
        raise ValueError(f'the option "{option}" is needed.')
    return value
