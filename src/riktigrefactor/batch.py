"""Batch mode: several refactorings applied together (the specification's request-and-result-protocol.md, "Batch mode").

Every action's location refers to the original files (snapshot semantics), and the tool maps it through the edits of
the other actions. Renames are planned and verified jointly; every other refactoring is run again on the result of the
actions before it, so batch mode needs no code for a new refactoring (see refactorings.py). The steps:
  1. Each action runs alone on the snapshot; an action that refuses there is refused with its own reasons.
  2. Textual overlap: an action whose edits overlap an earlier action's edits is refused. A rename's edits inside the
     text that another refactoring replaces are not an overlap: that refactoring then uses the new names.
  3. The renames are verified together with one re-binding check, which accepts swaps (`a->b` with `b->a`) and
     refuses merges (`a->c` with `b->c` in one scope). A rename that is refused alone only because of what its new
     name would collide with is accepted when the renames it is linked to by name make the combination check pass.
  4. Each other action, in file and position order, runs again on the result of all the edits accepted so far, at its
     mapped location, with all its checks and its own verification; one that refuses there conflicts with them.
When two actions conflict, the later one is refused, and its reasons name the lines it conflicts with.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from riktigrefactor.commit_message import (
    AppliedAction,
    CommitMessage,
    allow_options_of_a_rename_relied_on,
    allow_options_relied_on,
    batch_commit_message,
)
from riktigrefactor.names_in_options import (
    existing_names_in_options,
    new_names_in_options,
)
from riktigrefactor.protocol import (
    ALLOW_CALLER_INFO_CHANGES_OPTION,
    EXPERIMENTAL_OPTION,
    KEEP_NAME_OPTION,
    KEEP_OPTION,
    Location,
    Position,
    Reason,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Refused,
    RenameRequest,
    RequestMistakeError,
    Result,
    Success,
    TextEdit,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import OverRange
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.rename import (
    RenamePlan,
    RenameRefusalCodes,
    check_renames_together,
    plan_rename,
    verify_rename_plan,
)
from riktigrefactor.selection_pattern import (
    check_locations_are_in_the_workspace,
    locate_by_pattern,
    with_further_locations_found,
)
from riktigrefactor.semantics import Symbol
from riktigrefactor.tool_descriptions import TOOL_DESCRIPTIONS
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import EditSpan, Workspace, apply_spans


class BatchRefusalCodes:
    """The refusal codes of batch mode (see refusal-codes.md)."""

    EDITS_OVERLAP = "batch-edits-overlap"
    SEMANTIC_CONFLICT = "batch-semantic-conflict"


class BatchStatus:
    SUCCESS = "success"
    PARTIAL = "partial"
    REFUSED = "refused"


class BatchRequestError(Exception):
    """A line of the batch is not a request: the batch cannot be run at all."""


@dataclass(frozen=True)
class BatchAction:
    line: int
    """The 1-based line of the action in the JSON Lines input."""
    refactoring: str
    request: Any
    """The refactoring's request; None for a refactoring that this tool does not implement, or when `refusal` is set."""
    refusal: Reason | None = None
    """Why the action's location cannot be found from its `selectionPattern` alone."""
    opts_in: bool = False
    """Whether the options have `experimental`, also when there is no request to hold it."""
    options: dict[str, Any] | None = None
    """The options as the request gave them."""


@dataclass(frozen=True)
class ActionResult:
    line: int
    refactoring: str
    result: Result
    conflicts_with: tuple[int, ...] = ()
    """The lines of the actions that this refused action conflicts with."""

    def to_json(self) -> dict[str, Any]:
        result = {
            "line": self.line,
            "refactoring": self.refactoring,
            **self.result.to_json(),
        }
        del result["workspaceRoot"]
        if self.conflicts_with:
            result["conflictsWith"] = list(self.conflicts_with)
        return result


@dataclass(frozen=True)
class BatchResult:
    workspace_root: str
    status: str
    """`success` when every action applies; `refused` when nothing applies; `partial` in best-effort mode when some do."""
    edits: tuple[TextEdit, ...]
    """The edits to apply, relative to the snapshot; empty unless at least one action applies."""
    warnings: tuple[RefactoringWarning, ...]
    actions: tuple[ActionResult, ...]
    commit: CommitMessage | None = None
    """The message for the combined edits; None when nothing is applied."""

    def to_json(self) -> dict[str, Any]:
        result = {
            "status": self.status,
            "workspaceRoot": self.workspace_root,
            "edits": [edit.to_json() for edit in self.edits],
            "warnings": [warning.to_json() for warning in self.warnings],
            "results": [action.to_json() for action in self.actions],
        }
        if self.commit is not None:
            result["commit"] = self.commit.to_json()
        return result


# --------------------------------------------------------------------------------------------------------------------
# Reading the actions
# --------------------------------------------------------------------------------------------------------------------


def parse_actions(text: str, workspace: Workspace | None = None) -> list[BatchAction]:
    """Reads JSON Lines of protocol requests; blank lines are skipped. A request's `workspace`, if given, must be `workspace`."""
    actions = []
    for line_number, line in enumerate(text.split("\n"), start=1):
        if line.strip() == "":
            continue
        try:
            request_json = json.loads(line)
        except json.JSONDecodeError as error:
            raise BatchRequestError(f"line {line_number}: not JSON: {error}") from error
        actions.append(action_from_json(line_number, request_json, workspace))
    return actions


def action_from_json(
    line: int, request_json: Any, workspace: Workspace | None
) -> BatchAction:
    def fail(message: str) -> BatchRequestError:
        return BatchRequestError(f"line {line}: {message}")

    if not isinstance(request_json, dict):
        raise fail("a request is a JSON object.")
    refactoring = request_json.get("refactoring")
    if not isinstance(refactoring, str):
        raise fail('the request has no "refactoring".')
    named_workspace = request_json.get("workspace")
    if named_workspace is not None and workspace is not None:
        if (
            not isinstance(named_workspace, str)
            or Path(named_workspace).resolve() != workspace.root.resolve()
        ):
            raise fail(
                f"the request's workspace {named_workspace!r} is not the batch's workspace {workspace.root_text}."
            )
    if refactoring not in REFACTORINGS_BY_NAME:
        return BatchAction(line, refactoring, None)
    location = request_json.get("location")
    if not isinstance(location, dict) or not isinstance(location.get("file"), str):
        raise fail('the request has no "location" with a "file".')
    selection_pattern = location.get("selectionPattern")
    if selection_pattern is not None and not isinstance(selection_pattern, str):
        raise fail('"selectionPattern" is not a string.')
    options = request_json.get("options") or {}
    if not isinstance(options, dict):
        raise fail('"options" is not an object.')
    descriptor = REFACTORINGS_BY_NAME[refactoring]
    taken = _options_taken_by(refactoring)
    for name in options:
        if name not in taken:
            raise fail(
                f'{refactoring} does not take the option "{name}"; it takes {", ".join(sorted(taken))}.'
            )
    try:
        opts_in = true_or_false_option(options, EXPERIMENTAL_OPTION)
        true_or_false_option(options, ALLOW_CALLER_INFO_CHANGES_OPTION)
    except ValueError as error:
        raise fail(str(error)) from error
    if (
        location.get("start") is None
        and location.get("end") is None
        and selection_pattern is not None
    ):
        if workspace is None:
            raise fail(
                'a location with only a "selectionPattern" is found in the workspace, and none was given.'
            )
        is_range = isinstance(descriptor.location_kind, OverRange)
        try:
            whole_location = locate_by_pattern(
                location["file"], selection_pattern, is_range, workspace
            )
        except RefusalError as refusal:
            return BatchAction(line, refactoring, None, refusal.to_reason(), opts_in)
        except RequestMistakeError as error:
            raise fail(str(error)) from error
    else:
        start = _position_from_json(location.get("start"), fail)
        end = start
        if location.get("end") is not None:
            end = _position_from_json(location.get("end"), fail)
        whole_location = Location(location["file"], start, end, selection_pattern)
    try:
        request = descriptor.request_from_protocol(whole_location, options)
        if workspace is not None:
            check_locations_are_in_the_workspace(request, workspace)
    except (ValueError, RequestMistakeError) as error:
        raise fail(str(error)) from error
    return BatchAction(line, refactoring, request, opts_in=opts_in, options=options)


def _options_taken_by(refactoring: str) -> set[str]:
    taken = {*TOOL_DESCRIPTIONS[refactoring].options, EXPERIMENTAL_OPTION}
    if refactoring != "rename":
        taken.add(ALLOW_CALLER_INFO_CHANGES_OPTION)
    if KEEP_OPTION in taken:
        taken.add(KEEP_NAME_OPTION)
    return taken


def _position_from_json(position_json: Any, fail) -> Position:
    if not isinstance(position_json, dict):
        raise fail('a position is an object with "line" and "column".')
    line, column = position_json.get("line"), position_json.get("column")
    if type(line) is not int or type(column) is not int:
        raise fail('a position\'s "line" and "column" are integers.')
    return Position(line, column)


# --------------------------------------------------------------------------------------------------------------------
# Running the batch
# --------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Span:
    file: str
    start: int
    end: int

    def intersects(self, other: _Span) -> bool:
        return (
            self.file == other.file
            and self.start < other.end
            and other.start < self.end
        )

    def contains(self, other: _Span) -> bool:
        return (
            self.file == other.file
            and self.start <= other.start
            and other.end <= self.end
        )

    def strictly_contains_offset(self, file: str, offset: int) -> bool:
        return self.file == file and self.start < offset < self.end


@dataclass
class _Replayed:
    """An action that is run again on the result of the actions before it."""

    locations: tuple[_Span, ...]
    """The text of the request's location, then of its further locations, in the snapshot."""
    regions: tuple[_Span, ...]
    """The text that the action replaces when it runs alone on the snapshot."""
    warnings: tuple[RefactoringWarning, ...] = ()
    allow_options_relied_on: tuple[str, ...] = ()
    """The `allow...` options that the action needs on the result of the actions before it."""
    replaced_occurrences: int | None = None


@dataclass
class _AppliedSpan:
    span: EditSpan
    owner: int


@dataclass
class _Refusal:
    reasons: tuple[Reason, ...]
    conflicts_with: tuple[int, ...] = ()


def _start_and_end(request: Any) -> tuple[Position, Position]:
    if hasattr(request, "position"):
        return request.position, request.position
    return request.start, request.end


def _length_change(span: EditSpan) -> int:
    return len(span.new_text) - (span.end_offset - span.start_offset)


def run_batch(
    actions: Sequence[BatchAction],
    workspace: Workspace,
    *,
    best_effort: bool = False,
    allow_experimental: bool = False,
) -> BatchResult:
    """Runs the actions together on the workspace, which is not modified.

    Atomic by default: if any action is refused, the result has no edits. With `best_effort`, the edits of the actions
    that succeed without conflict are kept. `allow_experimental` gives every action the option `experimental`.
    """
    return _Batch(actions, workspace, allow_experimental).run(best_effort)


class _Batch:
    def __init__(
        self,
        actions: Sequence[BatchAction],
        workspace: Workspace,
        allow_experimental: bool,
    ) -> None:
        self.allow_experimental = allow_experimental
        self.actions = list(actions)
        self.snapshot = workspace
        self.refusals: dict[int, _Refusal] = {}
        self.rename_plans: dict[int, RenamePlan] = {}
        self.refused_alone_for_collision: dict[int, RefusalError] = {}
        self.replayed: dict[int, _Replayed] = {}
        self.applied: dict[str, list[_AppliedSpan]] = {}
        self.rename_spans_cache: dict[int, list[_Span]] = {}

    def line(self, index: int) -> int:
        return self.actions[index].line

    def lines(self, indexes: Iterable[int]) -> tuple[int, ...]:
        return tuple(sorted({self.line(index) for index in indexes}))

    def location(self, index: int) -> Location | None:
        request = self.actions[index].request
        if request is None:
            return None
        start, end = _start_and_end(request)
        return Location(request.file, start, end)

    def refuse(
        self, index: int, code: str, message: str, conflicts_with: Iterable[int] = ()
    ) -> None:
        reason = Reason(code, message, self.location(index))
        self.refusals[index] = _Refusal((reason,), self.lines(conflicts_with))

    def describe_lines(self, indexes: Iterable[int]) -> str:
        return ", ".join(str(line) for line in self.lines(indexes))

    def run(self, best_effort: bool) -> BatchResult:
        for index, action in enumerate(self.actions):
            self.check_alone(index, action)
        self.refuse_overlaps()
        self.combine_renames()
        self.replay_actions()
        return self.result(best_effort)

    # ---- 1. each action alone, on the snapshot ----

    def check_alone(self, index: int, action: BatchAction) -> None:
        refactoring = REFACTORINGS_BY_NAME.get(action.refactoring)
        if refactoring is not None and refactoring.is_experimental:
            if self.allow_experimental and action.request is not None:
                action = replace(action, request=refactoring.opted_in(action.request))
                self.actions[index] = action
            if not (
                self.allow_experimental
                or action.opts_in
                or getattr(action.request, "experimental", False)
            ):
                reason = refactoring.experimental_refusal_reason(self.location(index))
                self.refusals[index] = _Refusal((reason,))
                return
        if action.refusal is not None:
            self.refusals[index] = _Refusal((action.refusal,))
            return
        request = action.request
        if request is None or refactoring is None:
            self.refuse(
                index,
                RefusalCodes.NOT_IMPLEMENTED,
                f"The refactoring {action.refactoring!r} is not implemented.",
            )
            return
        if isinstance(request, RenameRequest):
            try:
                other_renames = [
                    other.request
                    for other in self.actions
                    if other is not action and isinstance(other.request, RenameRequest)
                ]
                plan = plan_rename(request, self.snapshot, other_renames)
            except RefusalError as refusal:
                self.refusals[index] = _Refusal((refusal.to_reason(),))
                return
            try:
                verify_rename_plan(self.snapshot, plan)
            except RefusalError as refusal:
                if refusal.code != RenameRefusalCodes.BINDING_WOULD_CHANGE:
                    self.refusals[index] = _Refusal((refusal.to_reason(),))
                    return
                self.refused_alone_for_collision[index] = refusal
            self.rename_plans[index] = plan
            return
        try:
            request = with_further_locations_found(request, self.snapshot)
        except RefusalError as refusal:
            self.refusals[index] = _Refusal((refusal.to_reason(),))
            return
        self.actions[index] = replace(action, request=request)
        result = refactoring.run(request, self.snapshot)
        if isinstance(result, Refused):
            self.refusals[index] = _Refusal(result.reasons)
            return
        if any(
            self.snapshot.relative_path(edit.file) not in self.snapshot.files
            for edit in result.edits
        ):
            reason = Reason(
                RefusalCodes.NOT_IMPLEMENTED,
                "Batch mode cannot run an action that creates a file yet.",
            )
            self.refusals[index] = _Refusal((reason,))
            return
        start, end = _start_and_end(request)
        locations = [
            Location(request.file, start, end),
            *getattr(request, "additional_occurrences", ()),
        ]
        if getattr(request, "keep", None) is not None:
            locations.append(request.keep)
        self.replayed[index] = _Replayed(
            tuple(
                self.span_between(location.file, location.start, location.end)
                for location in locations
            ),
            tuple(
                self.span_between(edit.file, edit.start, edit.end)
                for edit in result.edits
            ),
            result.warnings,
        )

    def span_between(self, path: str, start: Position, end: Position) -> _Span:
        file = self.snapshot.file(path)
        return _Span(
            file.path, file.offset_of_position(start), file.offset_of_position(end)
        )

    def rename_spans(self, index: int) -> list[_Span]:
        cached = self.rename_spans_cache.get(index)
        if cached is not None:
            return cached
        spans = [
            self.span_between(edit.file, edit.start, edit.end)
            for edit in self.rename_plans[index].edits
        ]
        self.rename_spans_cache[index] = spans
        return spans

    # ---- 2. textual overlap ----

    def refuse_overlaps(self) -> None:
        kept: list[int] = []
        for index in range(len(self.actions)):
            if index in self.refusals:
                continue
            overlapping = [other for other in kept if self.overlap(other, index)]
            changing_a_name = [
                other for other in kept if self.names_that_would_change(other, index)
            ]
            if overlapping:
                self.refuse(
                    index,
                    BatchRefusalCodes.EDITS_OVERLAP,
                    f"The action edits text that line {self.describe_lines(overlapping)} also edits.",
                    overlapping,
                )
            elif changing_a_name:
                names = set().union(
                    *(
                        self.names_that_would_change(other, index)
                        for other in changing_a_name
                    )
                )
                self.refuse(
                    index,
                    BatchRefusalCodes.SEMANTIC_CONFLICT,
                    f"Together with line {self.describe_lines(changing_a_name)}, the name {', '.join(sorted(names))} in "
                    "an option could mean something else than in the original files.",
                    changing_a_name,
                )
            else:
                kept.append(index)

    def names_that_would_change(self, first: int, second: int) -> set[str]:
        """The names in the options of one action that the other gives to something, or takes from it."""
        return (
            self.names_in_options(first) & self.names_given_or_taken(second)
            | self.names_in_options(second) & self.names_given_or_taken(first)
        )  # fmt: skip

    def names_in_options(self, index: int) -> set[str]:
        return existing_names_in_options(self.options(index))

    def names_given_or_taken(self, index: int) -> set[str]:
        if index in self.rename_plans:
            return self.names_of(index)
        return new_names_in_options(self.options(index))

    def options(self, index: int) -> dict[str, Any]:
        return self.actions[index].request.to_json("").get("options", {})

    def overlap(self, first: int, second: int) -> bool:
        if first in self.rename_plans and second in self.rename_plans:
            return any(
                a.intersects(b)
                for a in self.rename_spans(first)
                for b in self.rename_spans(second)
            )
        if first in self.replayed and second in self.replayed:
            return any(
                a.intersects(b)
                for a in self.replayed[first].regions
                for b in self.replayed[second].regions
            )
        rename, other = (
            (first, second) if first in self.rename_plans else (second, first)
        )
        return self.rename_overlaps(self.rename_spans(rename), self.replayed[other])

    @staticmethod
    def rename_overlaps(spans: list[_Span], replayed: _Replayed) -> bool:
        for span in spans:
            if any(
                span.intersects(region) and not region.contains(span)
                for region in replayed.regions
            ):
                return True
            for boundary in (*replayed.locations, *replayed.regions):
                if any(
                    span.strictly_contains_offset(boundary.file, offset)
                    for offset in (boundary.start, boundary.end)
                ):
                    return True
        return False

    # ---- 3. renames, verified together ----

    def combination_failure(self, indexes: Sequence[int]) -> RefusalError | None:
        """None when the renames together pass the re-binding check, else the failure."""
        edits: list[TextEdit] = []
        renamed_symbols: dict[Symbol, str] = {}
        renamed_attributes: dict[tuple[str, int], str] = {}
        kept_by_some_rename: set[tuple[str, int]] = set()
        for index in indexes:
            edits.extend(self.rename_plans[index].edits)
            renamed_symbols.update(self.rename_plans[index].renamed_symbols)
            renamed_attributes.update(self.rename_plans[index].renamed_attributes)
            kept_by_some_rename.update(
                self.rename_plans[index].occurrences_keeping_their_name
            )
        if not edits:
            return None
        renamed_by_some_rename = {
            (edit.file, self.snapshot.file(edit.file).offset_of_position(edit.start))
            for edit in edits
        }
        try:
            check_renames_together([self.rename_plans[index] for index in indexes])
            verify_edits(
                self.snapshot,
                edits,
                renamed_symbols=renamed_symbols,
                renamed_attributes=renamed_attributes,
                occurrences_keeping_their_name=frozenset(
                    kept_by_some_rename - renamed_by_some_rename
                ),
            )
        except RefusalError as failure:
            return failure
        return None

    def candidate_renames(self) -> list[int]:
        return sorted(
            index for index in self.rename_plans if index not in self.refusals
        )

    def combine_renames(self) -> None:
        candidates = self.candidate_renames()
        fine_alone = [
            index
            for index in candidates
            if index not in self.refused_alone_for_collision
        ]
        colliding_alone = [
            index for index in candidates if index in self.refused_alone_for_collision
        ]
        accepted: list[int] = []
        if self.combination_failure(fine_alone) is None:
            accepted = list(fine_alone)
        else:
            for index in fine_alone:
                failure = self.combination_failure([*accepted, index])
                if failure is None:
                    accepted.append(index)
                    continue
                partners = [
                    other
                    for other in accepted
                    if self.combination_failure([other, index]) is not None
                ]
                self.refuse(
                    index,
                    BatchRefusalCodes.SEMANTIC_CONFLICT,
                    f"Together with line {self.describe_lines(partners or accepted)}, the rename would change what a name "
                    f"refers to: {failure.message}",
                    partners or accepted,
                )
        for group in self.groups_linked_by_name(colliding_alone):
            if self.combination_failure([*accepted, *group]) is None:
                accepted.extend(group)
                continue
            for index in group:
                refusal = self.refused_alone_for_collision[index]
                self.refusals[index] = _Refusal((refusal.to_reason(),))
        for index in accepted:
            for edit in self.rename_plans[index].edits:
                file = self.snapshot.file(edit.file)
                span = EditSpan(
                    file.offset_of_position(edit.start),
                    file.offset_of_position(edit.end),
                    edit.new_text,
                )
                self.applied.setdefault(file.path, []).append(_AppliedSpan(span, index))
        for spans in self.applied.values():
            spans.sort(
                key=lambda applied: (applied.span.start_offset, applied.span.end_offset)
            )

    def groups_linked_by_name(self, indexes: list[int]) -> list[list[int]]:
        """Groups the renames where one's new name is another's old name, or two have the same new name (as in a swap)."""
        group_of = {index: index for index in indexes}

        def root(index: int) -> int:
            while group_of[index] != index:
                index = group_of[index]
            return index

        names = {index: self.names_of(index) for index in indexes}
        for first in indexes:
            for second in indexes:
                if first < second and names[first] & names[second]:
                    group_of[root(second)] = root(first)
        groups: dict[int, list[int]] = {}
        for index in indexes:
            groups.setdefault(root(index), []).append(index)
        return list(groups.values())

    def names_of(self, index: int) -> set[str]:
        plan = self.rename_plans[index]
        return {symbol.name for symbol in plan.renamed_symbols} | set(
            plan.renamed_symbols.values()
        )

    # ---- 4. the other actions, each on the result of the edits before it ----

    def current_texts(self, paths: Iterable[str]) -> dict[str, str]:
        return {
            path: apply_spans(
                self.snapshot.files[path].text,
                [applied.span for applied in self.applied.get(path, [])],
            )
            for path in paths
        }

    def spans_in_current_text(self, path: str) -> list[tuple[_Span, _AppliedSpan]]:
        """Each applied edit of the file, with where its new text is now."""
        result = []
        delta = 0
        for applied in self.applied.get(path, []):
            span = applied.span
            start = span.start_offset + delta
            result.append((_Span(path, start, start + len(span.new_text)), applied))
            delta += _length_change(span)
        return result

    def map_location(self, location: _Span) -> _Span | None:
        """Where the location is now, or None when the text it refers to has been replaced."""
        spans = [applied.span for applied in self.applied.get(location.file, [])]
        for applied in self.applied.get(location.file, []):
            span = applied.span
            if any(
                span.start_offset < offset < span.end_offset
                for offset in (location.start, location.end)
            ):
                return None
            if (
                applied.owner not in self.rename_plans
                and span.start_offset <= location.start < span.end_offset
            ):
                return None
        start = location.start + sum(
            _length_change(span) for span in spans if span.end_offset <= location.start
        )
        if location.end == location.start:
            return _Span(location.file, start, start)
        end = location.end + sum(
            _length_change(span)
            for span in spans
            if span.end_offset <= location.end and span.start_offset < location.end
        )
        return _Span(location.file, start, end)

    def replay_actions(self) -> None:
        pending = [index for index in self.replayed if index not in self.refusals]
        if not pending:
            return
        current = self.snapshot.with_texts(self.current_texts(self.applied))

        def first_edit(index: int) -> tuple[str, int]:
            replayed = self.replayed[index]
            first = min(
                replayed.regions or replayed.locations,
                key=lambda span: (span.file, span.start),
            )
            return first.file, first.start

        for index in sorted(pending, key=first_edit):
            current = self.replay(index, current)

    def refuse_after_earlier_edits(self, index: int, what_happens: str) -> None:
        replayed = self.replayed[index]
        files = {span.file for span in (*replayed.locations, *replayed.regions)}
        others = {
            applied.owner for path in files for applied in self.applied.get(path, [])
        }
        if not others:
            others = {
                applied.owner for spans in self.applied.values() for applied in spans
            }
        self.refuse(
            index,
            BatchRefusalCodes.SEMANTIC_CONFLICT,
            f"After the edits of line {self.describe_lines(others)}, {what_happens}",
            others,
        )

    def request_in_current_text(self, index: int, current: Workspace) -> Any:
        """The action's request with its locations mapped, or None when one of them has been replaced."""
        request = self.actions[index].request
        locations = []
        for location in self.replayed[index].locations:
            mapped = self.map_location(location)
            if mapped is None:
                return None
            file = current.file(mapped.file)
            locations.append(
                Location(
                    mapped.file,
                    file.position_of_offset(mapped.start),
                    file.position_of_offset(mapped.end),
                )
            )
        first, *additional = locations
        # The selection pattern described the snapshot, where it has already been checked.
        changes: dict[str, Any] = {"selection_pattern": None}
        if hasattr(request, "position"):
            changes["position"] = first.start
        else:
            changes["start"], changes["end"] = first.start, first.end
        if getattr(request, "keep", None) is not None:
            changes["keep"] = additional.pop()
        if additional:
            changes["additional_occurrences"] = tuple(additional)
        return replace(request, **changes)

    def replay(self, index: int, current: Workspace) -> Workspace:
        action = self.actions[index]
        request = self.request_in_current_text(index, current)
        if request is None:
            self.refuse_after_earlier_edits(
                index, "the text at the location has been replaced."
            )
            return current
        result = REFACTORINGS_BY_NAME[action.refactoring].run(request, current)
        if isinstance(result, Refused):
            reason = result.reasons[0]
            self.refuse_after_earlier_edits(
                index, f"{action.refactoring} refuses: [{reason.code}] {reason.message}"
            )
            return current
        edits_alone = Counter(region.file for region in self.replayed[index].regions)
        applied = None
        if Counter(edit.file for edit in result.edits) == edits_alone:
            applied = self.merged_with_applied(index, current.edit_spans(result.edits))
        if applied is None:
            self.refuse_after_earlier_edits(
                index, f"{action.refactoring} replaces different text."
            )
            return current
        self.applied.update(applied)
        new_texts = self.current_texts(applied)
        if new_texts != current.apply_edits(result.edits):
            raise RefusalError(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                "The batch's edits do not reproduce the replayed action.",
            )
        self.replayed[index].warnings = result.warnings
        self.replayed[index].replaced_occurrences = result.replaced_occurrences
        self.replayed[index].allow_options_relied_on = allow_options_relied_on(
            action.refactoring, request, current, result
        )
        return current.with_texts(new_texts)

    def merged_with_applied(
        self, index: int, edits_of_current_text: dict[str, list[EditSpan]]
    ) -> dict[str, list[_AppliedSpan]] | None:
        """The applied edits, relative to the snapshot, with these added, for the files they change.

        An edit may replace the whole of an earlier rename's edit. None when it would change any other earlier edit.
        """
        merged = {}
        for path, edits in edits_of_current_text.items():
            earlier = self.spans_in_current_text(path)
            absorbed: set[int] = set()
            added: list[tuple[_Span, _AppliedSpan]] = []
            for edit in edits:
                start, end = edit.start_offset, edit.end_offset
                change_before = 0
                change_inside = 0
                for position, (now, applied) in enumerate(earlier):
                    if now.end <= start:
                        change_before += _length_change(applied.span)
                    elif now.start >= end:
                        continue
                    elif (
                        start <= now.start
                        and now.end <= end
                        and applied.owner in self.rename_plans
                    ):
                        change_inside += _length_change(applied.span)
                        absorbed.add(position)
                    else:
                        return None
                span = EditSpan(
                    start - change_before,
                    end - change_before - change_inside,
                    edit.new_text,
                )
                added.append((_Span(path, start, end), _AppliedSpan(span, index)))
            kept = [
                pair
                for position, pair in enumerate(earlier)
                if position not in absorbed
            ]
            in_order = sorted(
                [*added, *kept], key=lambda pair: (pair[0].start, pair[0].end)
            )
            merged[path] = [applied for _, applied in in_order]
        return merged

    # ---- the result ----

    def edits_of(self, index: int) -> tuple[TextEdit, ...]:
        edits = []
        for path, spans in sorted(self.applied.items()):
            for applied in spans:
                if applied.owner == index:
                    span = applied.span
                    edits.append(
                        self.snapshot.edit(
                            path, span.start_offset, span.end_offset, span.new_text
                        )
                    )
        return tuple(edits)

    def warnings_of(self, index: int) -> tuple[RefactoringWarning, ...]:
        if index in self.rename_plans:
            return self.rename_plans[index].warnings
        return self.replayed[index].warnings

    def replaced_occurrences_of(self, index: int) -> int | None:
        if index in self.rename_plans:
            return None
        return self.replayed[index].replaced_occurrences

    def result(self, best_effort: bool) -> BatchResult:
        root = self.snapshot.root_text
        results = []
        for index, action in enumerate(self.actions):
            refusal = self.refusals.get(index)
            if refusal is not None:
                results.append(
                    ActionResult(
                        action.line,
                        action.refactoring,
                        Refused(root, refusal.reasons),
                        refusal.conflicts_with,
                    )
                )
            else:
                success = Success(
                    root,
                    self.edits_of(index),
                    self.warnings_of(index),
                    replaced_occurrences=self.replaced_occurrences_of(index),
                )
                results.append(ActionResult(action.line, action.refactoring, success))
        succeeded = [action for action in results if isinstance(action.result, Success)]
        if not self.refusals:
            status = BatchStatus.SUCCESS
        elif best_effort and succeeded:
            status = BatchStatus.PARTIAL
        else:
            status = BatchStatus.REFUSED
        edits: tuple[TextEdit, ...] = ()
        warnings: tuple[RefactoringWarning, ...] = ()
        if status != BatchStatus.REFUSED:
            # In the order of the applied edits, which matters where two actions insert at the same place.
            edits = tuple(
                self.snapshot.edit(
                    path,
                    applied.span.start_offset,
                    applied.span.end_offset,
                    applied.span.new_text,
                )
                for path, spans in sorted(self.applied.items())
                for applied in spans
            )
            warnings = tuple(
                warning for action in succeeded for warning in action.result.warnings
            )  # type: ignore[union-attr]
        message = None
        if status != BatchStatus.REFUSED and succeeded:
            message = batch_commit_message(
                [
                    AppliedAction(
                        action.refactoring,
                        action.request,
                        self.allow_options_relied_on_by(index),
                        tuple(warning.code for warning in self.warnings_of(index)),
                        action.options,
                    )
                    for index, action in enumerate(self.actions)
                    if index not in self.refusals
                ],
                self.snapshot,
                edits,
            )
        return BatchResult(root, status, edits, warnings, tuple(results), message)

    def allow_options_relied_on_by(self, index: int) -> tuple[str, ...]:
        if index in self.replayed:
            return self.replayed[index].allow_options_relied_on
        return allow_options_of_a_rename_relied_on(
            self.actions[index].request, self.snapshot, self.rename_plans[index]
        )
