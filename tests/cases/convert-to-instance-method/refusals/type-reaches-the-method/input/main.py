def label(game):  # |label
    return "text"


class Game:
    def show(self):
        return label(self)


class Other:
    pass


game = Game()
assert type(game).show(Other()) == "text"
