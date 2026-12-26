"""The names that the options of a request hold.

In a batch they mean what has the name in the original files, but an action runs after the renames of the batch. So an
action whose options name something conflicts with one that gives or takes that name.
"""

from __future__ import annotations

import re
from typing import Any

OPTIONS_WITH_EXISTING_NAMES = frozenset(
    ["condition", "keepName", "newLocalNames", "parameters", "receiver", "target"]
)
"""A name, a path such as `pricing.Pricing`, an expression, a list of names, or names with what they become."""

OPTIONS_WITH_NEW_NAMES = frozenset(
    ["newLocalNames", "newName", "parameterName", "receiverName", "typeName"]
)

_NAME = re.compile(r"[^\W\d]\w*")


def existing_names_in_options(options: dict[str, Any]) -> set[str]:
    return {
        name
        for option in OPTIONS_WITH_EXISTING_NAMES & options.keys()
        for text in _texts(options[option])
        for name in _NAME.findall(text)
    }


def new_names_in_options(options: dict[str, Any]) -> set[str]:
    names = set()
    for option in OPTIONS_WITH_NEW_NAMES & options.keys():
        value = options[option]
        names.update(value.values() if isinstance(value, dict) else [value])
    return names


def _texts(value: Any) -> list[str]:
    """Of an object, the keys."""
    return [value] if isinstance(value, str) else list(value)
