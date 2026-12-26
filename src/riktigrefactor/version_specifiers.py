"""Which minor versions of Python a version specifier allows, such as `>=3.8,<4` or `^3.8` (that of Poetry)."""

from __future__ import annotations

import re

_MINOR_VERSIONS = [(2, minor) for minor in range(8)] + [
    (3, minor) for minor in range(100)
]
_CLAUSE = re.compile(
    r"(===|==|!=|<=|>=|~=|<|>|\^|~|=|)v?([0-9]{1,4}(?:\.[0-9]{1,4}){0,2})(\.\*)?"
    r"([-_.]?(?:alpha|beta|preview|pre|dev|a|b|c|rc)[-_.]?[0-9]*)?"
)
_SPACE_AFTER_AN_OPERATOR = re.compile(r"([=<>~^!])\s+")


class SpecifierError(ValueError):
    pass


class _Clause:
    def __init__(self, text: str) -> None:
        match = _CLAUSE.fullmatch(text)
        if match is None:
            raise SpecifierError(text)
        self.operator, release, star, prerelease = match.groups()
        self.parts = tuple(int(part) for part in release.split("."))
        self.has_star = star is not None
        self.is_final = 0 if prerelease else 1
        if self.operator == "~=" and (len(self.parts) == 1 or self.has_star):
            raise SpecifierError(text)
        if self.has_star and (self.operator in (">", "^", "~") or prerelease):
            raise SpecifierError(text)

    @property
    def patches_to_try(self) -> set[int]:
        """The others are allowed when one of these is, since only here a comparison changes."""
        patch = (*self.parts, 0, 0)[2]
        return {0, max(patch - 1, 0), patch, patch + 1}

    def allows(self, candidate: tuple[int, int, int]) -> bool:
        given = (*self.parts, 0, 0)[:3]
        shown = candidate[: len(self.parts)]
        order = (*candidate, 1)
        bound = (*given, self.is_final)
        if self.operator in ("", "=", "==", "===", "!="):
            is_equal = shown == self.parts if self.has_star else order == bound
            return is_equal != (self.operator == "!=")
        if self.operator == "<=":
            return shown <= self.parts if self.has_star else order <= bound
        if self.operator == "<":
            return order < bound
        if self.operator == ">":
            return order > bound
        if order < bound:
            return False
        if self.operator == "~=":
            return candidate[: len(self.parts) - 1] == self.parts[:-1]
        if self.operator == "^":
            return candidate[0] == self.parts[0]
        if self.operator == "~":
            return candidate[: len(self.parts[:2])] == self.parts[:2]
        return True


def minor_versions_allowed(specifier: str) -> tuple[tuple[int, int], ...]:
    """In order. Raises `SpecifierError` for one that is not understood, or that allows no version of Python."""
    alternatives = [
        [
            _Clause(clause)
            for clause in re.split(r"[,\s]+", alternative.strip())
            if clause not in ("", "*")
        ]
        for alternative in re.split(
            r"\|\|?", _SPACE_AFTER_AN_OPERATOR.sub(r"\1", specifier)
        )
    ]
    allowed = tuple(
        minor_version
        for minor_version in _MINOR_VERSIONS
        if any(_allow(clauses, minor_version) for clauses in alternatives)
    )
    if not allowed:
        raise SpecifierError(specifier)
    return allowed


def _allow(clauses: list[_Clause], minor_version: tuple[int, int]) -> bool:
    patches = {0}.union(*(clause.patches_to_try for clause in clauses))
    return any(
        all(clause.allows((*minor_version, patch)) for clause in clauses)
        for patch in patches
    )
