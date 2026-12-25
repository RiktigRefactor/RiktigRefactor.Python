class Game:
    def __init__(self):
        self.p = 1  # |p


def state_of(anything):
    return anything.__getstate__()


assert [len(name) for name in state_of(Game())] == [1]
