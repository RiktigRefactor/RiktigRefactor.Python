kept = []


def keep(described):
    kept.append(described)
    return described


@keep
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
        return kept[0].total(game)
    except AttributeError:
        return None


assert total_of(Game()) is None
