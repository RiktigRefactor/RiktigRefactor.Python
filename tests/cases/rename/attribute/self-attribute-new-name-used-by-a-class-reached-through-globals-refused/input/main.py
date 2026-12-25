class Match:
    def __init__(self):
        self.points = 3

    def total(self):
        return self.points


class Game:
    def __init__(self):
        self.p = 0  # |p


def total_of(game):
    try:
        return globals()['Match'].total(game)
    except AttributeError:
        return None


assert Match().total() == 3
assert total_of(Game()) is None
