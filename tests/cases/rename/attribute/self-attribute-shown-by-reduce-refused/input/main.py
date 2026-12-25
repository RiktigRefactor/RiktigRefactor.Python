class Game:
    def __init__(self):
        self.p = 1  # |p


def state_of(anything):
    return anything.__reduce_ex__(2)[2]


assert [len(name) for name in state_of(Game())] == [1]
