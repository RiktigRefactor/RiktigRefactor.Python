def score(lead):
    if lead > 0:
        # [
        if lead == 1:
            return "Advantage"
        # ]
    return "Win"


assert [score(1), score(2)] == ["Advantage", "Win"]
