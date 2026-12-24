NAMES = {0: "Love", 1: "Fifteen", 2: "Thirty"}


def tie_score(points):
    result = ""
    if points == 0:  # |if
        result = "Love"
    if points == 1:
        result = "Fifteen"
    if points == 2:
        result = "Thirty"
    return result + "-All"


for points in range(3):
    assert tie_score(points) == NAMES[points] + "-All"
assert tie_score(3) == "-All"
