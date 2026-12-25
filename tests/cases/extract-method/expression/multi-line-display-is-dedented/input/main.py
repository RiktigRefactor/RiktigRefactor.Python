class Game:
    def __init__(self, points):
        self.points = points

    def score(self):
        if self.points < 9:
            result = (
                # [
                {
                    0: "Love-All",
                    1: """Fifteen
                    All""",
                }.get(self.points, "Deuce")
                # ]
            )
        else:
            result = "Win"
        return result


assert Game(1).score() == "Fifteen\n" + " " * 20 + "All"
assert [Game(5).score(), Game(9).score()] == ["Deuce", "Win"]
