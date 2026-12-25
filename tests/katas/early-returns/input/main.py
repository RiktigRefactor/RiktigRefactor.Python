class OtherGame:
    def __init__(self):
        self.points = 3

    def total(self):
        return self.points


class Game:
    def __init__(self, p):
        self.p = p

    def score(self):
        result = ""
        if self.p == 0:
            result = "Love"
            return result
        if self.p < 3:
            if self.p == 1:
                result += "Fifteen"
                result = result + "!"
            else:
                result = "Thirty"
        else:
            result = "Forty"
        return result


assert OtherGame().total() == 3
assert [Game(p).score() for p in (0, 1, 2, 3)] == [
    "Love",
    "Fifteen!",
    "Thirty",
    "Forty",
]
