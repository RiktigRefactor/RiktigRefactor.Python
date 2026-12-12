from helpers import *


def _doubled(value):
    return "main's own"


assert twice(4) == 8
assert _doubled(1) == "main's own"
