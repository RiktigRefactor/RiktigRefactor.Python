def label(game):  # |label
    return "label"


class Game:
    def show(self):
        return label(self)


handlers = [label]
assert handlers[0](Game()) == "label"
