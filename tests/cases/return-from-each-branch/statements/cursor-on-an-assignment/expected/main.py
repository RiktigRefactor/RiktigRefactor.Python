def endgame_score(score_difference):
    if score_difference == 1:
        return "Advantage player1"
    elif score_difference == -1:
        return "Advantage player2"
    elif score_difference >= 2:
        return "Win for player1"
    else:
        return "Win for player2"


assert endgame_score(1) == "Advantage player1"
assert endgame_score(-1) == "Advantage player2"
assert endgame_score(2) == "Win for player1"
assert endgame_score(-2) == "Win for player2"
