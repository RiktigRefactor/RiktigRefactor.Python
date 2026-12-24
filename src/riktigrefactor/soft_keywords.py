"""`keyword.softkwlist`, which is empty before Python 3.10 and new in 3.9."""

import keyword

SOFT_KEYWORDS = frozenset({*getattr(keyword, "softkwlist", []), "_", "case", "match"})
"""Also refused where they are ordinary names yet, because the program may move to a later Python."""
