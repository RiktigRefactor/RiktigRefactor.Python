def label(game):  # |label
    return "label"


class Game:
    def __init__(self):
        self.label = "attribute"

    def show(self):
        return label(self)


assert Game().show() == "label"
