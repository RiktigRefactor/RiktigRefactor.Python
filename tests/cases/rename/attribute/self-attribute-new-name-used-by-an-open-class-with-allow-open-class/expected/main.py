class Match:
    def __init__(self):
        self.points = 3

    def total(self):
        return self.points


class Game:
    def __init__(self):
        self.points = 0

    def total(self):
        return self.points


assert [kind().total() for kind in [Match, Game]] == [3, 0]
