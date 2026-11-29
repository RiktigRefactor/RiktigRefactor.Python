LIMIT = 1


def capped(game, limit=LIMIT):  # |capped
    return limit


class Game:
    LIMIT = 2

    def show(self):
        return capped(self)


assert Game().show() == 1
