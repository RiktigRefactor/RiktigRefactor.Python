class Game:
    def __init__(self, player1_points, player2_points):
        self.player1_points = player1_points
        self.player2_points = player2_points


def running_score(self, _result):
    if 1 == 1:  # |if
        points = self.player1_points
    else:
        _result += "-"
        points = self.player2_points
    _result += {0: "Love", 1: "Fifteen", 2: "Thirty", 3: "Forty"}[points]
    return _result


assert running_score(Game(1, 3), "") == "Fifteen"
assert running_score(Game(0, 2), "") == "Love"
