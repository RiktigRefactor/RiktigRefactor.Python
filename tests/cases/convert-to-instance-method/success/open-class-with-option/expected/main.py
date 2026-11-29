class Game:
    def __init__(self, name):
        self.name = name

    def show(self):
        return self.describe()

    def describe(game):
        return "game " + game.name


for game_class in (Game,):
    assert game_class("a").show() == "game a"
