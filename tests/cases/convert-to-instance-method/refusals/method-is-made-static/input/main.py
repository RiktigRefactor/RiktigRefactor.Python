def label(game):  # |label
    return "label"


class Game:
    def show(self):
        return label(self)

    detached = staticmethod(show)


class Other:
    pass


assert Game().detached(Other()) == "label"
