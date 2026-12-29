from typing import Dict


def size(
    counts: Dict[  # |counts
        str,
        int,
    ] = None,
):
    return len(counts or {})


assert size() == 0
