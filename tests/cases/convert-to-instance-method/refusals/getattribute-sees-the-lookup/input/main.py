looked_up = []


def label(game):  # |label
    return "label"


class Game:
    def __getattribute__(self, name):
        looked_up.append(name)
        return object.__getattribute__(self, name)

    def show(self):
        return label(self)


assert Game().show() == "label"
assert looked_up == ["show"]
