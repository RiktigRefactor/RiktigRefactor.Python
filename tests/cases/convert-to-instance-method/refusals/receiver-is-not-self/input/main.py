def label(thing):  # |label
    return "label"


class Game:
    def show(self, other):
        return label(other)


class Other:
    pass


assert Game().show(Other()) == "label"
