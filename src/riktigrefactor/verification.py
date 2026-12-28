"""Verification after transformation (the specification's correctness-and-refusal-principles.md, "Verification after transformation").

`verify_edits` checks, for a refactoring's edits:
  1. every edited file parses and `compile()`s;
  2. the re-binding check: every occurrence outside the edited regions, and every occurrence inside an edited
     region that the caller expects to be preserved, binds to the same symbol after the edits as before
     (accounting for `renamed_symbols`), and no new occurrence appears.
A failure raises `RefusalError` with the code `internal-verification-failed` (a bug in the refactoring).
"""

from __future__ import annotations

import warnings
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import accumulate

from riktigrefactor.protocol import (
    RefusalCodes,
    RefusalError,
    SemanticModelError,
    TextEdit,
    nested_too_deeply,
)
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    analyze_workspace,
)
from riktigrefactor.workspace import EditSpan, SourceFile, Workspace


def _verification_failed(message: str) -> RefusalError:
    return RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, message)


class OffsetShifter:
    """Maps offsets in the text before edits to the text after them."""

    def __init__(self, spans: Sequence[EditSpan]) -> None:
        self.spans = sorted(
            spans, key=lambda span: (span.start_offset, span.end_offset)
        )
        # The spans do not overlap, so their ends are in order too.
        self._ends = [span.end_offset for span in self.spans]
        lengthened = (
            len(span.new_text) - (span.end_offset - span.start_offset)
            for span in self.spans
        )
        self._lengthened_before = [0, *accumulate(lengthened)]

    def shift(self, offset: int) -> int | None:
        """The offset after the edits, or None when the offset is inside or at the start of replaced text."""
        index = bisect_right(self._ends, offset)
        if index < len(self.spans) and self.spans[index].start_offset <= offset:
            return None
        return offset + self._lengthened_before[index]

    def touching_span_index(self, start_offset: int, end_offset: int) -> int | None:
        """The first span that replaces some of the text, or inserts text inside it."""
        index = bisect_right(self._ends, start_offset)
        if index < len(self.spans) and self.spans[index].start_offset < end_offset:
            return index
        return None

    def new_span_bounds(self, index: int) -> tuple[int, int]:
        span = self.spans[index]
        new_start = span.start_offset + self._lengthened_before[index]
        return new_start, new_start + len(span.new_text)


@dataclass(frozen=True)
class _Fingerprint:
    role: OccurrenceRole
    symbol: Symbol
    alternatives: tuple[Symbol, ...]
    origin: Symbol


class _Mapper:
    def __init__(
        self,
        before: WorkspaceBindings,
        shifters: Mapping[str, OffsetShifter],
        renamed_symbols: Mapping[Symbol, str],
        returned_imports: frozenset[Symbol] = frozenset(),
        moved_symbols: Mapping[Symbol, Symbol] | None = None,
        occurrences_keeping_their_name: frozenset[tuple[str, int]] = frozenset(),
        renamed_attributes: Mapping[tuple[str, int], str] | None = None,
        occurrences_with_one_meaning: frozenset[tuple[str, int]] = frozenset(),
    ) -> None:
        self.occurrences_with_one_meaning = occurrences_with_one_meaning
        self.renamed_attributes = renamed_attributes or {}
        self.occurrences_keeping_their_name = occurrences_keeping_their_name
        self.moved_symbols = moved_symbols or {}
        self.returned_imports = returned_imports
        self.before = before
        self.shifters = shifters
        self.renamed_symbols = renamed_symbols
        self._symbol_before_by_symbol_after: dict[Symbol, Symbol] = {}

    def map_symbol(self, symbol: Symbol) -> Symbol | None:
        """The symbol as it should be after the edits; None when its scopes were rewritten by the edits.

        Raises when two different symbols would become the same one (a merge, such as a rename that collides).
        """
        mapped = self._map_symbol(symbol)
        if mapped is not None:
            other = self._symbol_before_by_symbol_after.setdefault(mapped, symbol)
            if other != symbol:
                raise _verification_failed(
                    f"{_describe(other)} and {_describe(symbol)} would be the same symbol after the edits."
                )
        return mapped

    def _map_symbol(self, symbol: Symbol) -> Symbol | None:
        if symbol in self.moved_symbols:
            return self.moved_symbols[symbol]
        scope = []
        if symbol.scope:
            module = self.before.modules[symbol.module]
            shifter = self.shifters.get(module.file.path)
            for key in symbol.scope:
                shifted = (
                    shifter.shift(key.start_offset) if shifter else key.start_offset
                )
                if shifted is None:
                    return None
                scope.append(type(key)(key.kind, shifted))
        name = self.renamed_symbols.get(symbol, symbol.name)
        return Symbol(symbol.kind, symbol.module, tuple(scope), name)

    def _origin_before(self, symbol: Symbol) -> Symbol:
        """The origin of an import alias; a returned import (see `verify_edits`) is its own origin."""
        chain = self.before.alias_chain(symbol)
        for link in chain:
            if link in self.returned_imports:
                return link
        return chain[-1]

    def fingerprint(self, occurrence: Occurrence) -> _Fingerprint | None:
        new_name = self.renamed_attributes.get(
            (occurrence.file, occurrence.start_offset)
        )
        if new_name is not None:
            renamed = occurrence.symbol.with_name(new_name)
            return _Fingerprint(occurrence.role, renamed, (), renamed)
        if (
            occurrence.file,
            occurrence.start_offset,
        ) in self.occurrences_keeping_their_name:
            return _Fingerprint(
                occurrence.role,
                occurrence.symbol,
                _alternatives_to_compare(occurrence),
                occurrence.symbol,
            )
        symbol = self.map_symbol(occurrence.symbol)
        origin = self.map_symbol(self._origin_before(occurrence.symbol))
        if self.has_one_meaning(occurrence):
            occurrence = replace(occurrence, alternatives=())
        alternatives = [
            self.map_symbol(alternative)
            for alternative in _alternatives_to_compare(occurrence)
        ]
        if (
            symbol is None
            or origin is None
            or any(alternative is None for alternative in alternatives)
        ):
            return None
        return _Fingerprint(
            occurrence.role,
            symbol,
            tuple(a for a in alternatives if a is not None),
            origin,
        )

    def has_one_meaning(self, occurrence: Occurrence) -> bool:
        return (
            occurrence.file,
            occurrence.start_offset,
        ) in self.occurrences_with_one_meaning


def _alternatives_to_compare(occurrence: Occurrence) -> tuple[Symbol, ...]:
    """The members that an unknown attribute can be do not change which name it looks up."""
    return (
        ()
        if occurrence.symbol.kind is SymbolKind.ATTRIBUTE
        else occurrence.alternatives
    )


def symbols_after_edits(
    before: WorkspaceBindings,
    shifters: Mapping[str, OffsetShifter],
    moved_symbols: Mapping[Symbol, Symbol] | None = None,
) -> Callable[[Symbol], Symbol | None]:
    """Maps each symbol to what it is after the edits; None when its scopes were rewritten by the edits."""
    return _Mapper(before, shifters, {}, moved_symbols=moved_symbols).map_symbol


def _fingerprint_of_new(
    after: WorkspaceBindings, occurrence: Occurrence
) -> _Fingerprint:
    return _Fingerprint(
        occurrence.role,
        occurrence.symbol,
        _alternatives_to_compare(occurrence),
        after.origin_of(occurrence.symbol),
    )


def verify_edits(
    workspace: Workspace,
    edits: Sequence[TextEdit],
    *,
    renamed_symbols: Mapping[Symbol, str] | None = None,
    edited_regions_are_rewritten: bool = False,
    returned_imports: frozenset[Symbol] = frozenset(),
    moved_symbols: Mapping[Symbol, Symbol] | None = None,
    occurrences_keeping_their_name: frozenset[tuple[str, int]] = frozenset(),
    renamed_attributes: Mapping[tuple[str, int], str] | None = None,
    occurrences_with_one_meaning: frozenset[tuple[str, int]] = frozenset(),
) -> Workspace:
    """Returns the workspace after the edits, or raises `RefusalError` (internal-verification-failed).

    `renamed_symbols` maps each symbol (as it is before the edits) that the refactoring renames to its new name.
    Occurrences touched by an edit are compared region by region: the multiset of (role, symbol, alternatives,
    origin) inside the replaced text must equal the one inside its replacement. With
    `edited_regions_are_rewritten=True` (for refactorings such as Extract Non-capturing Lambda / IIFE that restructure the edited
    code) those regions, and symbols whose scopes start inside them, are not compared; the refactoring must check
    them itself. Occurrences outside the edited regions are always compared.
    `moved_symbols` maps each symbol that the refactoring moves to another scope to the symbol it becomes.
    `occurrences_keeping_their_name` are the (file, start offset) of occurrences of a renamed symbol that are not
    renamed, such as another class's `self.name`, which shares its symbol with the renamed attribute.
    `renamed_attributes` gives the new name of an attribute at a (file, start offset), such as a use of a method: every
    attribute with the same spelling is one symbol, and those of other objects keep their name or get another.
    `occurrences_with_one_meaning` are the (file, start offset) of names in a class body that the body has certainly
    bound before, such as `total` in `@total.setter`, so they cannot mean a global, as such a name otherwise can.
    `returned_imports` are import-bound symbols (as before the edits) that the refactoring turned into plain
    variables: they were bound by an import inside the edited text, which now returns the name, so they stop being
    import aliases. Any other change of an alias's origin is still a failure.
    """
    renamed_symbols = renamed_symbols or {}
    new_texts = workspace.apply_edits(edits)
    new_workspace = _reparse_and_compile(workspace, new_texts)
    try:
        before = analyze_workspace(workspace)
        after = analyze_workspace(new_workspace)
    except SemanticModelError as error:
        raise _verification_failed(
            f"The edited workspace cannot be analyzed: {error.message}"
        ) from error
    shifters = {
        path: OffsetShifter(spans)
        for path, spans in workspace.edit_spans(edits).items()
    }
    mapper = _Mapper(
        before,
        shifters,
        renamed_symbols,
        returned_imports,
        moved_symbols,
        occurrences_keeping_their_name,
        renamed_attributes,
        occurrences_with_one_meaning,
    )
    for symbol in renamed_symbols:  # finds a merge also when nothing uses the symbols
        mapper.map_symbol(symbol)
    for path in workspace.files:
        _compare_file(
            path,
            before,
            after,
            shifters.get(path, OffsetShifter([])),
            mapper,
            edited_regions_are_rewritten,
        )
    return new_workspace


def _reparse_and_compile(
    workspace: Workspace, new_texts: Mapping[str, str]
) -> Workspace:
    try:
        new_workspace = workspace.with_texts(new_texts)
    except RefusalError as error:
        if error.code in (
            RefusalCodes.NESTED_TOO_DEEPLY,
            RefusalCodes.UNSUPPORTED_ENCODING,
        ):
            raise
        raise _verification_failed(
            f"The edited workspace does not parse: {error.message}"
        ) from error
    for path, text in new_texts.items():
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(text, path, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as error:
            raise _verification_failed(
                f"{path} does not compile after the edits: {error}"
            ) from error
        except RecursionError as error:
            raise nested_too_deeply(path) from error
    return new_workspace


_KINDS_THAT_ARE_NOT_FOLLOWED = {
    SymbolKind.ATTRIBUTE,
    SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE,
}


def _compare_file(
    path: str,
    before: WorkspaceBindings,
    after: WorkspaceBindings,
    shifter: OffsetShifter,
    mapper: _Mapper,
    edited_regions_are_rewritten: bool,
) -> None:
    new_by_position: dict[tuple[int, OccurrenceRole], list[Occurrence]] = {}
    for occurrence in after.occurrences_in_file(path):
        new_by_position.setdefault(
            (occurrence.start_offset, occurrence.role), []
        ).append(occurrence)
    consumed: set[int] = set()
    old_in_region: dict[int, list[Occurrence]] = {}
    old_file = before.workspace.files[path]
    for old in before.occurrences_in_file(path):
        region = shifter.touching_span_index(old.start_offset, old.end_offset)
        if region is not None:
            old_in_region.setdefault(region, []).append(old)
            continue
        expected = mapper.fingerprint(old)
        new_start = shifter.shift(old.start_offset)
        if new_start is None:
            continue
        candidates = new_by_position.get((new_start, old.role), [])
        if expected is None:
            if not edited_regions_are_rewritten:
                raise _verification_failed(
                    f"{path}: a scope of {old.source_name} was rewritten by the edits."
                )
            consumed.update(id(c) for c in candidates)
            continue
        if len(candidates) != 1:
            raise _verification_failed(
                f"{path}:{_line(old_file, old)}: {old.source_name} ({old.role.value}) has no counterpart after the edits."
            )
        consumed.add(id(candidates[0]))
        actual = _fingerprint_of_new(after, candidates[0])
        if actual != expected:
            if actual.symbol.kind in _KINDS_THAT_ARE_NOT_FOLLOWED:
                raise RefusalError(
                    RefusalCodes.BINDING_CANNOT_BE_FOLLOWED,
                    f"After the edits, the module or function through which {old.source_name} is looked up here would "
                    "be a value that the tool does not follow, such as the result of a call, so it could not tell "
                    "what the name refers to.",
                    old_file.location_of_offsets(old.start_offset, old.end_offset),
                )
            raise _verification_failed(
                f"{path}:{_line(old_file, old)}: {old.source_name} ({old.role.value}) bound to "
                f"{_describe(expected.symbol)} before and binds to {_describe(actual.symbol)} after the edits."
            )
    if edited_regions_are_rewritten:
        return
    new_occurrences = sorted(
        after.occurrences_in_file(path), key=lambda occurrence: occurrence.start_offset
    )
    new_starts = [occurrence.start_offset for occurrence in new_occurrences]
    for index in [
        *old_in_region,
        *(i for i in range(len(shifter.spans)) if i not in old_in_region),
    ]:
        new_start, new_end = shifter.new_span_bounds(index)
        new_in_region = [
            occurrence
            for occurrence in new_occurrences[
                bisect_left(new_starts, new_start) : bisect_right(new_starts, new_end)
            ]
            if occurrence.end_offset <= new_end
        ]
        consumed.update(id(occurrence) for occurrence in new_in_region)
        _compare_region(
            path,
            after,
            mapper,
            shifter.spans[index],
            old_in_region.get(index, []),
            new_in_region,
        )
    for new in after.occurrences_in_file(path):
        if id(new) not in consumed:
            raise _verification_failed(
                f"{path}: {new.source_name} ({new.role.value}) appeared outside the edited regions."
            )


def _compare_region(
    path: str,
    after: WorkspaceBindings,
    mapper: _Mapper,
    span: EditSpan,
    old_occurrences: list[Occurrence],
    new_occurrences: list[Occurrence],
) -> None:
    expected = Counter(mapper.fingerprint(o) for o in old_occurrences)
    if any(mapper.has_one_meaning(old) for old in old_occurrences):
        new_occurrences = [replace(new, alternatives=()) for new in new_occurrences]
    actual = Counter(_fingerprint_of_new(after, o) for o in new_occurrences)
    if expected != actual:
        raise _verification_failed(
            f"{path}: the names inside the edit at offset {span.start_offset} "
            "do not bind to the same symbols after the edit."
        )


def _line(file: SourceFile, occurrence: Occurrence) -> int:
    return file.position_of_offset(occurrence.start_offset).line


def _describe(symbol: Symbol) -> str:
    if symbol.kind is SymbolKind.BINDING:
        return f"{symbol.name} in {symbol.module}"
    return f"{symbol.kind.value} {symbol.name}"
