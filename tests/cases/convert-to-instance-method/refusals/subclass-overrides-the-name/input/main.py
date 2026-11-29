def label(game):  # |label
    return "base"


class Game:
    def show(self):
        return label(self)


class Special(Game):
    def label(self):
        return "special"


assert Special().show() == "base"
