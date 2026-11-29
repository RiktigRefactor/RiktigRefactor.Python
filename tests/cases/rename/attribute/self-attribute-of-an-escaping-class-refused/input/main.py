class Game:
    def __init__(self):
        self.p1points = 0  # |p1points

    def score(self):
        return self.p1points


assert [game_class().score() for game_class in [Game]] == [0]
