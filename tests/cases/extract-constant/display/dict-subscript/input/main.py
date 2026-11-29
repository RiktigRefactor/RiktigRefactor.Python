def running_score(player1_points, player2_points):
    result = ""
    for points in (player1_points, player2_points):
        if result:
            result += "-"
        result += {0: "Love", 1: "Fifteen", 2: "Thirty", 3: "Forty"}[points]  # [{0: "Love", 1: "Fifteen", 2: "Thirty", 3: "Forty"}]
    return result


assert running_score(0, 1) == "Love-Fifteen"
assert running_score(3, 2) == "Forty-Thirty"
