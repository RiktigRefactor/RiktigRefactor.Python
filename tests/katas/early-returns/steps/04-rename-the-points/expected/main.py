class OtherGame:
    def __init__(self):
        self.points = 3

    def total(self):
        return self.points


class Game:
    def __init__(self, p):
        self.points = p

    def score(self):
        result = ""
        if self.points == 0:
            return "Love"
        if self.points < 3:
            if self.points == 1:
                result += "Fifteen"
                return result + "!"
            else:
                return "Thirty"
        else:
            return "Forty"


assert OtherGame().total() == 3
assert [Game(p).score() for p in (0, 1, 2, 3)] == [
    "Love",
    "Fifteen!",
    "Thirty",
    "Forty",
]
