describers = []


class Match:
    def __init__(self):
        self.points = 3

    def describe(self):
        return f"{self.points} points"

    describers.append(describe)


class Game:
    def __init__(self):
        self.points = 0  # |points


def described(game):
    try:
        return describers[0](game)
    except AttributeError:
        return "nothing"


assert described(Game()) == "0 points"
