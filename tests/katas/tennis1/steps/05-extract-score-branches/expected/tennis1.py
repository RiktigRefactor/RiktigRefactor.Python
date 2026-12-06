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
            def _extracted1(self):
                result = {
                    0: "Love-All",
                    1: "Fifteen-All",
                    2: "Thirty-All",
                }.get(self.player1_points, "Deuce")
                return result
            result = _extracted1(self)
        elif self.player1_points >= 4 or self.player2_points >= 4:
            score_difference = self.player1_points - self.player2_points
            def _extracted2(score_difference):
                if score_difference == 1:
                    result = "Advantage player1"
                elif score_difference == -1:
                    result = "Advantage player2"
                elif score_difference >= 2:
                    result = "Win for player1"
                else:
                    result = "Win for player2"
                return result
            result = _extracted2(score_difference)
        else:
            def _extracted3(points, self, result):
                for i in range(1, 3):
                    if i == 1:
                        points = self.player1_points
                    else:
                        result += "-"
                        points = self.player2_points
                    result += {
                        0: "Love",
                        1: "Fifteen",
                        2: "Thirty",
                        3: "Forty",
                    }[points]
                return points, result
            points, result = _extracted3(points, self, result)
        return result