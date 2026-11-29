# keep this comment
def tie_score(self):
    text = """a
            b"""
    return self.points, text


class Game:
    points = 2

    def score(self, tied):
        if tied:
            result = tie_score(self)
        else:
            result = None
        return result


assert Game().score(True) == (2, "a\n            b")
assert Game().score(False) is None
