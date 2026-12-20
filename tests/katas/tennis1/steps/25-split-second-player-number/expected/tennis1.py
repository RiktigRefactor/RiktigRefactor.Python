POINT_NAMES = {
    0: "Love",
    1: "Fifteen",
    2: "Thirty",
    3: "Forty",
}

TIE_SCORES = {
    0: "Love-All",
    1: "Fifteen-All",
    2: "Thirty-All",
}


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
        if self.player1_points == self.player2_points:
            return self.tie_score()
        elif self.player1_points >= 4 or self.player2_points >= 4:
            return self.endgame_score()
        else:
            return self.running_score()

    def tie_score(self):
        _result = TIE_SCORES.get(self.player1_points, "Deuce")
        return _result

    def endgame_score(self):
        score_difference = self.player1_points - self.player2_points
        if score_difference == 1:
            return "Advantage player1"
        elif score_difference == -1:
            return "Advantage player2"
        elif score_difference >= 2:
            return "Win for player1"
        else:
            return "Win for player2"

    def running_score(self):
        _result = ""
        player_number = 1
        if player_number == 1:
            points = self.player1_points
        else:
            _result += "-"
            points = self.player2_points
        _result += POINT_NAMES[points]
        second_player_number = 2
        if second_player_number == 1:
            points = self.player1_points
        else:
            _result += "-"
            points = self.player2_points
        _result += POINT_NAMES[points]
        return _result
