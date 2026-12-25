class Match:
    def __init__(self):
        self.points = 3

    def total(self):
        return self.points


class Game:
    def __init__(self):
        self.p = 0  # |p

    def total(self):
        return self.p


assert [kind().total() for kind in [Match, Game]] == [3, 0]
