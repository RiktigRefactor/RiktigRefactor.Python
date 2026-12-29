from typing import Dict


def size(
    counts: Dict[  # |counts
        str,  # the name
        int,
    ],
):
    return len(counts)


assert size({}) == 0
