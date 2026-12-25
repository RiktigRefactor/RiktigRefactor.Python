class Match:
    def __init__(self):
        self.points = 3
        self.p = 7

    def total(self):
        return self.points, self.p


class Game:
    def __init__(self):
        self.points = 0

    def win(self):
        self.points += 1
        return self.points


match = Match()
game = Game()
assert game.win() == 1
assert match.total() == (3, 7)
