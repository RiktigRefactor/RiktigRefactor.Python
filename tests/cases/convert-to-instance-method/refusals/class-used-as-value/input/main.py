def describe(game):  # |describe
    return "game " + game.name


class Game:
    def __init__(self, name):
        self.name = name

    def show(self):
        return describe(self)


for game_class in (Game,):
    assert game_class("a").show() == "game a"
