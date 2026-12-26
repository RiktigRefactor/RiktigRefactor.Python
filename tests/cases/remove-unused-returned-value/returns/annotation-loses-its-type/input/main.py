from typing import Tuple


def endgame(lead: int) -> Tuple[int, str]:
    places = 2
    return places, "x" * lead  # |places


def score(lead):
    places, result = endgame(lead)
    return result


assert score(2) == "xx"
