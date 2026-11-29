class Game1:
    def __init__(self):
        self.p1points = 0  # |p1points

    def score(self):
        return self.p1points


class Game2:
    def __init__(self):
        self.p1points = 2

    def score(self):
        return self.p1points


assert [game_class().score() for game_class in [Game1, Game2]] == [0, 2]
