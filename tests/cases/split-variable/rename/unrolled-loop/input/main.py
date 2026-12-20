def score(first, second):
    result = ""
    player_number = 1
    if player_number == 1:
        points = first
    else:
        points = second
    result += str(points)
    player_number = 2  # |player_number
    if player_number == 1:
        points = first
    else:
        points = second
    result += str(points)
    return result, player_number


assert score(3, 4) == ("34", 2)
