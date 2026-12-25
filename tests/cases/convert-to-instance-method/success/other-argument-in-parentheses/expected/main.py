class Game:
    def __init__(self, points):
        self.points = points

    def best(self, points):
        return [
            self.larger((points)),
            self.larger((points + 1), (7)),
            self.larger (1, other=(points)),
            self.larger(
                (points),
            ),
        ]

    def larger(game, points, other=0):
        return max(game.points, points, other)


assert Game(2).best(3) == [3, 7, 3, 3]
