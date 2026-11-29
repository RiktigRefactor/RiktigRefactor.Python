# The score when both players have the same points.
def tie_score(game):  # |tie_score
    return {
        0: "Love-All",
        1: "Fifteen-All",
    }.get(game.points, "Deuce")


class Game:
    def __init__(self, points):
        self.points = points

    def score(self):
        return tie_score(self)


assert Game(0).score() == "Love-All"
assert Game(3).score() == "Deuce"
