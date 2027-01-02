"""Checks a location against its `selectionPattern` (the specification's request-and-result-protocol.md, "Checking the location"), and
finds a location from a `selectionPattern` alone ("Locating by pattern").
"""

from __future__ import annotations

import bisect
import re
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Tuple

from riktigrefactor.pattern_matching import (
    find_from_each_start,
    find_one_after_another,
    find_target,
    match_whole_target,
)
from riktigrefactor.protocol import (
    ChangeCommentRequest,
    CursorRequest,
    ExtractIifeRequest,
    ExtractMethodRequest,
    ExtractVariableRequest,
    GivenLocation,
    IntroduceParameterRequest,
    Location,
    RefusalCodes,
    RefusalError,
    RemoveCommentRequest,
    RenameRequest,
    ReplaceConditionWithKnownValueRequest,
)
from riktigrefactor.time_limited_matching import (
    SECONDS_FOR_MATCHING,
    MatchingTakesTooLongError,
    Search,
    spans_found,
)
from riktigrefactor.workspace import SourceFile, Workspace

if TYPE_CHECKING:
    from riktigrefactor.protocol import (
        ChainExclusiveIfsRequest,
        ConvertToInstanceMethodRequest,
        ExtractObjectFromArgumentsRequest,
        InlineFunctionRequest,
        IntroduceEmptyConditionalRequest,
        MakeMethodStaticRequest,
        MoveStaticMemberRequest,
        MoveToModuleRequest,
        RemoveEmptyConditionalRequest,
        ReorderParametersRequest,
        SplitVariableRequest,
    )

_LINE_BREAK = re.compile(r"\r\n|\r")
_MOST_PLACES_LISTED = 10
_LONGEST_SELECTION_QUOTED = 200

Span = Tuple[int, int]


def check_selection_pattern(
    request: RenameRequest
    | ExtractIifeRequest
    | ExtractMethodRequest
    | ExtractVariableRequest
    | IntroduceParameterRequest
    | ReplaceConditionWithKnownValueRequest
    | ChangeCommentRequest
    | RemoveCommentRequest
    | CursorRequest
    | ChainExclusiveIfsRequest
    | ConvertToInstanceMethodRequest
    | ExtractObjectFromArgumentsRequest
    | InlineFunctionRequest
    | IntroduceEmptyConditionalRequest
    | MakeMethodStaticRequest
    | MoveStaticMemberRequest
    | MoveToModuleRequest
    | RemoveEmptyConditionalRequest
    | ReorderParametersRequest
    | SplitVariableRequest,
    workspace: Workspace,
) -> None:
    """Raises `RefusalError` unless the request has no pattern or the pattern describes the code at its location."""
    if isinstance(
        request,
        (
            ExtractIifeRequest,
            ExtractMethodRequest,
            ExtractVariableRequest,
            IntroduceParameterRequest,
            ReplaceConditionWithKnownValueRequest,
            ChangeCommentRequest,
            RemoveCommentRequest,
        ),
    ):
        start_position, end_position = request.start, request.end
    else:
        start_position = end_position = request.position
    check_location_pattern(
        Location(request.file, start_position, end_position, request.selection_pattern),
        workspace,
    )


def locate_by_pattern(
    file_path: str, selection_pattern: str, is_range: bool, workspace: Workspace
) -> Location:
    """The location that the pattern's one group describes: a cursor at the group's start, or the group as a range.

    Raises `RefusalError` unless exactly one match (as `re.finditer` finds them) has the group in it.
    The location keeps the pattern, so the refactoring still checks it.
    """
    file = workspace.file(file_path)
    pattern = _compile(selection_pattern)
    if pattern.groups != 1:
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION_PATTERN,
            "To find the location, the selectionPattern needs one capturing group around the target.",
            suggestion="Put a group around the target, as in 'def (helper)\\('.",
        )
    text = _with_newline_line_breaks(file.text)
    group_spans = _spans_found(find_one_after_another, pattern, text)
    if not group_spans:
        raise RefusalError(
            RefusalCodes.PATTERN_NOT_FOUND,
            f"The selectionPattern {pattern.pattern!r} matches nowhere in {file.path}.",
            suggestion="Correct the selectionPattern from the code as it is.",
        )
    if len(group_spans) > 1:
        raise RefusalError(
            RefusalCodes.PATTERN_AMBIGUOUS,
            f"The selectionPattern {pattern.pattern!r} matches {len(group_spans)} times in {file.path}, "
            f"at {_describe_places(file, text, group_spans[:_MOST_PLACES_LISTED])}.",
            suggestion="Add context around the group so that the selectionPattern matches only the place you mean.",
        )
    [(group_start, group_end)] = group_spans
    _check_group_is_the_whole_target(file, text, (group_start, group_end), is_range)
    start = file.position_of_offset(
        _offset_before_newline_line_breaks(file.text, group_start)
    )
    end = start
    if is_range:
        end = file.position_of_offset(
            _offset_before_newline_line_breaks(file.text, group_end)
        )
    return Location(file.path, start, end, selection_pattern)


def check_locations_are_in_the_workspace(request: Any, workspace: Workspace) -> None:
    """Raises `RequestMistakeError` for a location, also a further one, in no file of the workspace or outside its file."""
    keep = getattr(request, "keep", None)
    further = [*getattr(request, "additional_occurrences", ())]
    if keep is not None:
        further.append(keep)
    if hasattr(request, "position"):
        start = end = request.position
    else:
        start, end = request.start, request.end
    for location in (Location(request.file, start, end), *further):
        file = workspace.file(location.file)
        if isinstance(location, Location):
            file.offset_of_position(location.start)
            file.offset_of_position(location.end)


def with_further_locations_found(request: Any, workspace: Workspace) -> Any:
    """The request where each further location that only has a pattern has the position that the pattern gives."""

    def found(location: GivenLocation, is_range: bool) -> Location:
        if isinstance(location, Location):
            return location
        return locate_by_pattern(
            location.file, location.selection_pattern, is_range, workspace
        )

    changes: dict[str, Any] = {}
    additional = getattr(request, "additional_occurrences", ())
    if additional:
        changes["additional_occurrences"] = tuple(
            found(location, True) for location in additional
        )
    keep = getattr(request, "keep", None)
    if keep is not None:
        changes["keep"] = found(keep, False)
    return replace(request, **changes) if changes else request


def _check_group_is_the_whole_target(
    file: SourceFile, text: str, group: Span, is_range: bool
) -> None:
    start, end = group
    if start == end:
        problem = "is empty"
    elif not is_range and _identifier_span_containing(text, start) != group:
        problem = f"holds {_quoted(text[start:end])}, which is not a whole identifier"
    else:
        return
    raise RefusalError(
        RefusalCodes.SELECTION_PATTERN_MISMATCH,
        f"The group of the selectionPattern matches at {_describe_places(file, text, [group])}, but it {problem}.",
        suggestion="Put the group around the whole target.",
    )


def _quoted(code: str) -> str:
    if len(code) > _LONGEST_SELECTION_QUOTED:
        code = code[:_LONGEST_SELECTION_QUOTED] + "..."
    return repr(code)


def _offset_before_newline_line_breaks(text: str, offset_in_newline_text: int) -> int:
    """The offset in `text` of an offset in `_with_newline_line_breaks(text)`, where each "\\r\\n" is one character."""
    newline_offsets_of_crlfs = [
        match.start() - index for index, match in enumerate(re.finditer("\r\n", text))
    ]
    return offset_in_newline_text + bisect.bisect_left(
        newline_offsets_of_crlfs, offset_in_newline_text
    )


def check_location_pattern(location: Location, workspace: Workspace) -> None:
    """Raises `RefusalError` unless the location has no pattern or the pattern describes the code at it."""
    if location.selection_pattern is None:
        return
    file = workspace.file(location.file)
    location_start = file.offset_of_position(location.start)
    location_end = file.offset_of_position(location.end)
    pattern = _compile(location.selection_pattern)

    text = _with_newline_line_breaks(file.text)
    start = len(_with_newline_line_breaks(file.text[:location_start]))
    end = len(_with_newline_line_breaks(file.text[:location_end]))
    is_cursor = location_start == location_end
    if is_cursor:
        start, end = _identifier_span_containing(text, start)

    if start < end and _pattern_describes(pattern, text, (start, end)):
        return
    raise RefusalError(
        RefusalCodes.SELECTION_PATTERN_MISMATCH,
        _mismatch_message(pattern, file, text, text[start:end], is_cursor),
        file.location_of_offsets(location_start, location_end),
        "Correct the line and column.",
    )


def _compile(selection_pattern: str) -> re.Pattern[str]:
    try:
        pattern = re.compile(selection_pattern, re.DOTALL | re.MULTILINE)
    except re.error as error:
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION_PATTERN,
            f"The selectionPattern is not a regular expression: {error}.",
        ) from error
    if pattern.groups > 1:
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION_PATTERN,
            "The selectionPattern has more than one capturing group.",
            suggestion="Keep one group around the target, and write the others as (?:...).",
        )
    return pattern


def _with_newline_line_breaks(text: str) -> str:
    return _LINE_BREAK.sub("\n", text)


def _continues_identifier(character: str) -> bool:
    return ("a" + character).isidentifier()


def _identifier_span_containing(text: str, offset: int) -> Span:
    """An empty span when the character at `offset` is not part of an identifier."""
    if offset >= len(text) or not _continues_identifier(text[offset]):
        return offset, offset
    start = offset
    while start > 0 and _continues_identifier(text[start - 1]):
        start -= 1
    end = offset
    while end < len(text) and _continues_identifier(text[end]):
        end += 1
    return start, end


def _pattern_describes(pattern: re.Pattern[str], text: str, target: Span) -> bool:
    if pattern.groups == 0:
        return bool(_spans_found(match_whole_target, pattern, text, target))
    return bool(_spans_found(find_target, pattern, text, target))


def _spans_found(
    search: Search, pattern: re.Pattern[str], text: str, target: Span | None = None
) -> list[Span]:
    try:
        return spans_found(search, pattern, text, target)
    except MatchingTakesTooLongError as error:
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION_PATTERN,
            f"The selectionPattern {pattern.pattern!r} takes longer than {SECONDS_FOR_MATCHING} seconds to match.",
            suggestion="Avoid a repetition in another one, as in '(?:.*\\n)+'; '.' also matches line breaks, so "
            "'.*?' alone can span lines.",
        ) from error


def _places_described(
    pattern: re.Pattern[str], text: str, is_cursor: bool
) -> list[Span]:
    search = find_from_each_start if pattern.groups == 1 else find_one_after_another
    places: list[Span] = []
    for start, end in spans_found(search, pattern, text):
        if start == end or (start, end) in places:
            continue
        if is_cursor and _identifier_span_containing(text, start) != (start, end):
            continue
        places.append((start, end))
        if len(places) == _MOST_PLACES_LISTED:
            break
    return places


def _mismatch_message(
    pattern: re.Pattern[str],
    file: SourceFile,
    text: str,
    selected: str,
    is_cursor: bool,
) -> str:
    if not selected:
        found = (
            "There is no identifier at the cursor."
            if is_cursor
            else "The selection is empty."
        )
    else:
        found = f"The text at the location is {_quoted(selected)}."
    try:
        places = _places_described(pattern, text, is_cursor)
    except MatchingTakesTooLongError:
        elsewhere = "Finding where it matches takes too long."
    else:
        if places:
            elsewhere = f"It matches at {_describe_places(file, text, places)}."
        else:
            elsewhere = "It matches nowhere in the file."
    return f"The selectionPattern {pattern.pattern!r} does not describe the location. {found} {elsewhere}"


def _describe_places(file: SourceFile, text: str, places: list[Span]) -> str:
    """Such as "2:5-2:10, 3:5-3:10", for spans of `text`, the file's text with newline line breaks."""
    normalized_file = SourceFile(file.path, text)
    described = []
    for start, end in places:
        first = normalized_file.position_of_offset(start)
        last = normalized_file.position_of_offset(end)
        described.append(f"{first.line}:{first.column}-{last.line}:{last.column}")
    return ", ".join(described)
