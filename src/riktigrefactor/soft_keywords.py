"""`keyword.softkwlist`, which is empty before Python 3.10."""

import keyword

SOFT_KEYWORDS = frozenset({*keyword.softkwlist, "_", "case", "match"})
"""Also refused where they are ordinary names yet, because the program may move to a later Python."""
