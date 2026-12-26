from typing import Tuple


def endgame(lead: int) -> str:
    places = 2
    return "x" * lead


def score(lead):
    result = endgame(lead)
    return result


assert score(2) == "xx"
