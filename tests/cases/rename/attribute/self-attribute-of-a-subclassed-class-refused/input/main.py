class Game:
    def __init__(self):
        self.p1points = 0  # |p1points

    def won_point(self):
        self.p1points += 1

    def score(self):
        return [self.p1points for _ in range(1)][0]


game = Game()
game.won_point()
assert game.score() == 1


class Child(Game):
    def peek(self):
        return self.p1points


assert Child().peek() == 0
