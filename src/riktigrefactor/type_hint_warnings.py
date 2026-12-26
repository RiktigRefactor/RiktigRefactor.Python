"""What Rename says about the type hints that it trusts, and about those that it misses."""

from __future__ import annotations

from riktigrefactor.class_families import ClassFamilies, Family
from riktigrefactor.protocol import RefactoringWarning
from riktigrefactor.rename_codes import TYPE_HINT_WARNING
from riktigrefactor.type_hints import Hint, NotKnown


def what_is_missing(not_known: NotKnown) -> str:
    where = not_known.location
    if where is None:
        return not_known.why
    return f"{not_known.why} ({where.file}:{where.start.line})"


def warnings_about_type_hints(
    families: ClassFamilies, family: Family, hints: set[Hint]
) -> list[RefactoringWarning]:
    warnings = [
        RefactoringWarning(
            TYPE_HINT_WARNING,
            f"The rename trusts {hint.text} which Python does not check; if it is wrong, the rename can change what the "
            "program does.",
            hint.location,
        )
        for hint in sorted(
            hints,
            key=lambda h: (
                h.location.file,
                h.location.start.line,
                h.location.start.column,
                h.text,
            ),
        )
    ]
    if families.type_hints is None:
        return warnings
    places = families.places_where_type_hints_name(family)
    if places:
        names = ", ".join(sorted({symbol.name for symbol in family}))
        warnings.append(
            RefactoringWarning(
                TYPE_HINT_WARNING,
                f"The rename trusts that nothing gets a class ({names}) by evaluating the type hints that name it, here "
                "and elsewhere; code that does can change what the program does.",
                places[0],
            )
        )
    return warnings
