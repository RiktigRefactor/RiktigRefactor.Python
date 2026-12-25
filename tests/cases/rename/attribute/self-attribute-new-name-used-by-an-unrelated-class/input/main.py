class Match:
    def __init__(self):
        self.points = 3
        self.p = 7

    def total(self):
        return self.points, self.p


class Game:
    def __init__(self):
        self.p = 0  # |p

    def win(self):
        self.p += 1
        return self.p


match = Match()
game = Game()
assert game.win() == 1
assert match.total() == (3, 7)
