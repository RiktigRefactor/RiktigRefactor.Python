def score(first, second):
    if first == second:
        return "Deuce"
    if first >= 4 or second >= 4:
        def _extracted1(first, second):
            lead = first - second
            if lead == 1:
                return "Advantage"
            if lead >= 2:
                return "Win"
            return "Behind"
        return _extracted1(first, second)
    return f"{first}-{second}"


assert [score(5, 4), score(6, 4), score(4, 5), score(1, 2), score(1, 1)] == ["Advantage", "Win", "Behind", "1-2", "Deuce"]
