def score(first, second):
    result = ""
    player_number = 1
    if player_number == 1:
        points = first
    else:
        points = second
    result += str(points)
    second_player = 2
    if second_player == 1:
        points = first
    else:
        points = second
    result += str(points)
    return result, second_player


assert score(3, 4) == ("34", 2)
