POINT_NAMES = {0: "Love", 1: "Fifteen", 2: "Thirty", 3: "Forty"}


def endgame_score(difference):
    if difference == 1:
        ending = "Advantage player1"
    elif difference == -1:
        ending = "Advantage player2"
    elif difference >= 2:
        ending = "Win for player1"
    else:
        ending = "Win for player2"
    result = ending
    return result

class Game:
    def __init__(self, player1_points, player2_points):
        self.player1_points = player1_points
        self.player2_points = player2_points

    def player1_score(self):
        return POINT_NAMES[self.player1_points]

    def score(self):
        if self.player1_points == self.player2_points:
            result = Game.tied_score(self)
        else:
            difference = self.player1_points - self.player2_points
            result = endgame_score(difference)
        return result

    @staticmethod
    def tied_score(game):
        return ({
            0: "Love-All",
            1: "Fifteen-All",
            2: "Thirty-All",
        }.get(game.player1_points, "Deuce"))


assert Game(2, 0).player1_score() == "Thirty"
assert [Game(1, 1).score(), Game(3, 3).score()] == ["Fifteen-All", "Deuce"]
assert [Game(4, 3).score(), Game(3, 4).score()] == [
    "Advantage player1",
    "Advantage player2",
]
assert [Game(4, 0).score(), Game(0, 4).score()] == [
    "Win for player1",
    "Win for player2",
]
