__default = "label"


def label(game):  # |label
    return __default


class Game:
    def show(self):
        return label(self)


assert Game().show() == "label"
