class Game:
    def __init__(self):
        self.player1_points = 0

    def won_point(self):
        self.player1_points += 1

    def score(self):
        return [self.player1_points for _ in range(1)][0]


game = Game()
game.won_point()
assert game.score() == 1
