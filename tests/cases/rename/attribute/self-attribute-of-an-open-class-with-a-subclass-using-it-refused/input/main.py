class Game:
    def __init__(self):
        self.p1points = 0  # |p1points


class LateGame(Game):
    def score(self):
        return self.p1points


assert LateGame().score() == 0
