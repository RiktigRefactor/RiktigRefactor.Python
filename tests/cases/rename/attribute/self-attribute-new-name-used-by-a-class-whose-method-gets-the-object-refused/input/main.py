class Match:
    def __init__(self):
        self.points = 3

    def total(self):
        try:
            return self.points
        except AttributeError:
            return None


class Game:
    def __init__(self):
        self.p = 0  # |p


assert Match().total() == 3
assert Match.total(Game()) is None
