class Game:
    def __init__(self):
        self.p = 1  # |p


def described(anything):
    return "{0.__dict__}".format(anything)


assert len(described(Game())) == len("{'?': 1}")
