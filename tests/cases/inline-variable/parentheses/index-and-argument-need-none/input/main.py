NAMES = {0: "Love", 1: "Fifteen"}


class Game:
    def __init__(self, points):
        self.points = points

    def name(self):
        points = self.points  # |points
        return NAMES[points]


assert Game(1).name() == "Fifteen"
