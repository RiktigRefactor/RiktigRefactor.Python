class Game:
    def __init__(self, player1_points, player2_points):
        self.player1_points = player1_points
        self.player2_points = player2_points


def running_score(self, _result):
    player_number = 1
    if player_number == 1:
        points = self.player1_points
    else:
        _result += "-"
        points = self.player2_points
    _result += {
        0: "Love",
        1: "Fifteen",
        2: "Thirty",
        3: "Forty",
    }[points]
    player_number = 2
    if player_number == 1:
        points = self.player1_points
    else:
        _result += "-"
        points = self.player2_points
    _result += {
        0: "Love",
        1: "Fifteen",
        2: "Thirty",
        3: "Forty",
    }[points]
    return _result


assert running_score(Game(1, 3), "") == "Fifteen-Forty"
assert running_score(Game(0, 2), "") == "Love-Thirty"
