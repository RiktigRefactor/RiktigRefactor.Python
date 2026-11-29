def running_score(game, _result):  # |_result
    for player_number in range(1, 3):
        if player_number == 2:
            _result += "-"
        _result += str(game[player_number - 1])
    return _result


def score(game):
    return running_score(game, "")


assert score((1, 2)) == "1-2"
assert running_score(_result="", game=(3, 4)) == "3-4"
