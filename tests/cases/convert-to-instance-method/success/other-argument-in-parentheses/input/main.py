def larger(game, points, other=0):
    return max(game.points, points, other)


class Game:
    def __init__(self, points):
        self.points = points

    def best(self, points):
        return [
            larger(self, (points)),  # |larger
            larger(self, (points + 1), (7)),
            larger (self, 1, other=(points)),
            larger(
                self,
                (points),
            ),
        ]


assert Game(2).best(3) == [3, 7, 3, 3]
