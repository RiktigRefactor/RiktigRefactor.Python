"""When a local of an inlined function can have the name of a variable that its caller already has, for Inline Function.

The inlined code then assigns the caller's variable. That cannot be seen when nothing reads the value that the variable
had before: the statement of the call assigns the variable anyway, as in `word = name_of(count, word)`, or nothing reads
it any more.
"""

from __future__ import annotations

import ast
import unicodedata
from dataclasses import dataclass

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.plain_values import holds_only_plain_values
from riktigrefactor.semantics import Occurrence, OccurrenceRole, Scope, Symbol
from riktigrefactor.workspace import SourceFile

_LOOPS = (ast.For, ast.AsyncFor, ast.While)
_PLAIN_ROLES = {
    OccurrenceRole.READ,
    OccurrenceRole.WRITE,
    OccurrenceRole.AUGMENTED_WRITE,
    OccurrenceRole.PARAMETER,
    OccurrenceRole.ANNOTATION_ONLY,
}
_READING_ROLES = {OccurrenceRole.READ, OccurrenceRole.AUGMENTED_WRITE}
_ROLES_THAT_USE_NO_VARIABLE = (
    OccurrenceRole.ATTRIBUTE_READ,
    OccurrenceRole.ATTRIBUTE_WRITE,
    OccurrenceRole.ATTRIBUTE_DELETE,
    OccurrenceRole.KEYWORD_ARGUMENT,
)
_COMPREHENSIONS_THAT_RUN_AT_ONCE = (ast.ListComp, ast.SetComp, ast.DictComp)


@dataclass(frozen=True)
class NamesInCaller:
    context: AnalyzedWorkspace
    file: SourceFile
    caller: Scope
    statement: ast.stmt
    """The statement that holds the call."""
    call: ast.Call

    def uses_of(self, name: str) -> list[Occurrence]:
        """Every use of the name in the caller that could be one of its variables, or that a new local would capture; not
        those of a nested function or comprehension that has a variable of its own with that name.
        """
        node = self.caller.node
        assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        start = min(
            [
                self.file.start_offset(node),
                *(self.file.start_offset(d) for d in node.decorator_list),
            ]
        )
        end = self.file.end_offset(node)
        depth = len(self.caller.path)
        return [
            use
            for use in self.context.bindings.occurrences_in_file(self.file.path)
            if start <= use.start_offset
            and use.end_offset <= end
            and use.role not in _ROLES_THAT_USE_NO_VARIABLE
            and name
            in (unicodedata.normalize("NFKC", use.source_name), use.symbol.name)
            and (
                use.alternatives
                or len(use.symbol.scope) <= depth
                or use.symbol.scope[:depth] != self.caller.path
            )
        ]

    def why_not_assignable(self, name: str) -> str | None:
        """Why the inlined code cannot assign the caller's variable with this name; None when nothing can see that it does."""
        uses = self.uses_of(name)
        if not uses:
            return None
        variable = uses[0].symbol
        if any(
            use.symbol != variable
            or use.alternatives
            or use.symbol.scope != self.caller.path
            or use.role not in _PLAIN_ROLES
            for use in uses
        ):
            return "uses it for something other than a plain variable of its own"
        if any(not self._runs_at_once(use.scope) for use in uses):
            return "has a nested function or class that uses its variable"
        call_start, call_end = self._span(self.call)
        reads = [use for use in uses if use.role in _READING_ROLES]
        if any(
            use.role not in _READING_ROLES and call_start <= use.start_offset < call_end
            for use in uses
        ):
            return "assigns its variable in an argument of the call"
        if self._statement_assigns(name):
            later = self._reads_that_may_see_an_interrupted_call(reads)
        else:
            later = self._reads_after_the_call(reads)
            if not later and not holds_only_plain_values(
                self.context, self.file, variable
            ):
                return (
                    "has an object in its variable that would be freed earlier, which could do something, as the end of a "
                    "TemporaryDirectory does"
                )
        if later:
            line = self.file.position_of_offset(later[0].start_offset).line
            return f"may still read its variable's value, on line {line}"
        return None

    def _span(self, node: ast.AST) -> tuple[int, int]:
        return self.file.start_offset(node), self.file.end_offset(node)

    def _runs_at_once(self, scope: Scope) -> bool:
        current: Scope | None = scope
        while current is not None and current.path != self.caller.path:
            if not isinstance(current.node, _COMPREHENSIONS_THAT_RUN_AT_ONCE):
                return False
            current = current.parent
        return current is not None

    def _statement_assigns(self, name: str) -> bool:
        """Whether the statement assigns the variable whenever the call returns and nothing raises."""
        if not isinstance(self.statement, ast.Assign):
            return False
        return any(
            isinstance(part, ast.Name) and part.id == name
            for target in self.statement.targets
            for part in (
                target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target]
            )
        )

    def _reads_that_may_see_an_interrupted_call(
        self, reads: list[Occurrence]
    ) -> list[Occurrence]:
        """Reads by the rest of the statement, and those where the program can go on after the inlined code raised: outside
        the block of the innermost `try` or `with` around the statement.
        """
        call_start, call_end = self._span(self.call)
        start, end = self._span(self.statement)
        block = self._block_of_innermost_try_or_with()
        return [
            read
            for read in reads
            if (
                start <= read.start_offset < end
                and not call_start <= read.start_offset < call_end
            )
            or (
                block is not None
                and not block[0] <= read.start_offset < block[1]
                and (read.start_offset >= block[1] or self._is_in_a_loop_around(read))
            )
        ]

    def _reads_after_the_call(self, reads: list[Occurrence]) -> list[Occurrence]:
        _, call_end = self._span(self.call)
        return [
            read
            for read in reads
            if read.start_offset >= call_end
            or self._is_in_a_loop_around(read)
            or self._is_a_target_of_the_statement(read)
        ]

    def _is_a_target_of_the_statement(self, read: Occurrence) -> bool:
        """`prices[key] = f()` reads `key` after the call, though it is written before it."""
        start, _ = self._span(self.statement)
        call_start, _ = self._span(self.call)
        return start <= read.start_offset < call_start

    def _is_in_a_loop_around(self, read: Occurrence) -> bool:
        """The next iteration may read it."""
        return any(
            isinstance(ancestor, _LOOPS)
            and self._span(ancestor)[0] <= read.start_offset < self._span(ancestor)[1]
            for ancestor, _ in self._ancestors()
        )

    def _block_of_innermost_try_or_with(self) -> tuple[int, int] | None:
        for ancestor, child in self._ancestors():
            is_try = hasattr(ancestor, "finalbody")
            if not is_try and not isinstance(ancestor, (ast.With, ast.AsyncWith)):
                continue
            for name in ("body", "orelse", "finalbody", "handlers"):
                block = getattr(ancestor, name, [])
                if any(child is member for member in block):
                    if name == "handlers":
                        return self._span(child)
                    return self._span(block[0])[0], self._span(block[-1])[1]
        return None

    def _ancestors(self) -> list[tuple[ast.AST, ast.AST]]:
        """The nodes around the statement in the caller, from the inside out, each with the child that leads to it."""
        found = []
        child: ast.AST = self.statement
        parent = self.context.parents.of(self.file, child)
        while parent is not None and parent is not self.caller.node:
            found.append((parent, child))
            child, parent = parent, self.context.parents.of(self.file, parent)
        return found


def is_read_by(
    context: AnalyzedWorkspace, file: SourceFile, variable: Symbol, node: ast.AST
) -> bool:
    start, end = file.start_offset(node), file.end_offset(node)
    return any(
        occurrence.symbol == variable and start <= occurrence.start_offset < end
        for occurrence in context.bindings.occurrences_in_file(file.path)
    )
