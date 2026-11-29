class Game:
    def show(self):
        return label(self)


try:
    Game().show()
except NameError:
    raised = True
else:
    raised = False
assert raised


def label(game):  # |label
    return "label"


assert Game().show() == "label"
