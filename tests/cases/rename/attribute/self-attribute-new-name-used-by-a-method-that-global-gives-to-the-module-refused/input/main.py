class Game:
    def __init__(self):
        self.p = 1  # |p


class Match:
    global shown

    def __init__(self):
        self.points = 10

    def shown(self):
        try:
            return self.points
        except AttributeError:
            return "none"


assert shown(Match()) == 10
assert shown(Game()) == "none"
