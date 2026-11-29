def endgame_score(score_difference):
    if score_difference == 1:
        _result = "Advantage player1"
    elif score_difference == -1:
        _result = "Advantage player2"  # |_result
    elif score_difference >= 2:
        _result = "Win for player1"
    else:
        _result = "Win for player2"
    return _result


assert endgame_score(1) == "Advantage player1"
assert endgame_score(-1) == "Advantage player2"
assert endgame_score(2) == "Win for player1"
assert endgame_score(-2) == "Win for player2"
