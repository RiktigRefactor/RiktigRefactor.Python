class Game:
    def __init__(self, points):
        self.points = points

    def score(self):
        return self.tie_score()

    # The score when both players have the same points.
    def tie_score(game):
        return {
            0: "Love-All",
            1: "Fifteen-All",
        }.get(game.points, "Deuce")


assert Game(0).score() == "Love-All"
assert Game(3).score() == "Deuce"
