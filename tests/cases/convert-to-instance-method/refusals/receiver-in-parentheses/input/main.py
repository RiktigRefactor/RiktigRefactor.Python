def larger(game, points):
    return max(game.points, points)


class Game:
    def __init__(self, points):
        self.points = points

    def best(self, points):
        return larger((self), points)  # |larger


assert Game(2).best(3) == 3
