class Game:
    def __init__(self):
        self.points = 1

    def score(self):
        result = ""
        if self.points == 0:  # |if
            result = "Love"
        if self.points == 1:
            result = "Fifteen"
        return result


assert Game().score() == "Fifteen"
