def label(game):  # |label
    return "label"


class Game:
    def show(self):
        try:
            label(self, 1)
        except TypeError as error:
            return str(error)


assert Game().show() == "label() takes 1 positional argument but 2 were given"
