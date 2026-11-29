def running_score(game, _result):  # |_result
    return _result + str(game)


def score(game):
    result = ""
    return running_score(game, result)


assert score(1) == "1"
