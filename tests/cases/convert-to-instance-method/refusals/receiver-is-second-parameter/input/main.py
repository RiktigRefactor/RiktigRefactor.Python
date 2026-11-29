def label(prefix, game):  # |label
    return prefix + "label"


class Game:
    def show(self):
        return label("a ", self)


assert Game().show() == "a label"
