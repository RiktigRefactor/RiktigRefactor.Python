class TennisGame1:
    def __init__(self, player1_name, player2_name):
        self.player1_name = player1_name
        self.player2_name = player2_name
        self.player1_points = 0
        self.player2_points = 0

    def won_point(self, player_name):
        if player_name == "player1":
            self.player1_points += 1
        else:
            self.player2_points += 1

    def score(self):
        result = ""
        points = 0
        if self.player1_points == self.player2_points:
            def tie_score(self):
                _result = {
                    0: "Love-All",
                    1: "Fifteen-All",
                    2: "Thirty-All",
                }.get(self.player1_points, "Deuce")
                return _result
            result = tie_score(self)
        elif self.player1_points >= 4 or self.player2_points >= 4:
            score_difference = self.player1_points - self.player2_points
            def endgame_score(score_difference):
                if score_difference == 1:
                    _result = "Advantage player1"
                elif score_difference == -1:
                    _result = "Advantage player2"
                elif score_difference >= 2:
                    _result = "Win for player1"
                else:
                    _result = "Win for player2"
                return _result
            result = endgame_score(score_difference)
        else:
            def running_score(points, self, _result):
                for player_number in range(1, 3):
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
                return points, _result
            points, result = running_score(points, self, result)
        return result