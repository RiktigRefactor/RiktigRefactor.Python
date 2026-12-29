from typing import Dict


def size(
    counts: object = None,
):
    return len(counts or {})


assert size() == 0
