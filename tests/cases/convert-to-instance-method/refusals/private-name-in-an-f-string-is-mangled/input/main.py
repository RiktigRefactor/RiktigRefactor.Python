__default = "title"


def label(game):  # |label
    return f"{__default}"


class Game:
    def show(self):
        return label(self)


assert Game().show() == "title"
