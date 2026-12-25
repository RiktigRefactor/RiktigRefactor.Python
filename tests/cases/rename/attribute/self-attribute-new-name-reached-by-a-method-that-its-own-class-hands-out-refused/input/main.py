describers = []


class Game:
    def __init__(self):
        self.p = 0  # |p

    def describe(self):
        return self.p

    describers.append(describe)


class Match:
    def __init__(self):
        self.points = 3


def described(match):
    try:
        return describers[0](match)
    except AttributeError:
        return None


assert described(Match()) is None
