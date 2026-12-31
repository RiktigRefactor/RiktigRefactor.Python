"""The keywords of the Python that the workspace is checked against."""

from riktigrefactor import names_of_the_running_python
from riktigrefactor.probe_client import PROBE, is_moved

_KEYWORDS = names_of_the_running_python.KEYWORDS
_SOFT_KEYWORDS = names_of_the_running_python.SOFT_KEYWORDS
if PROBE is not None and is_moved("keywords"):
    _KEYWORDS = PROBE.keywords
    _SOFT_KEYWORDS = PROBE.soft_keywords

SOFT_KEYWORDS = _SOFT_KEYWORDS | {"_", "case", "match"}
"""Also refused where they are ordinary names yet, because the program may move to a later Python."""


def is_keyword(name: str) -> bool:
    return name in _KEYWORDS
