class Game:
    points = 2

    def score(self, tied):
        if tied:
            # keep this comment
            def tie_score(self):  # |tie_score
                text = """a
            b"""
                return self.points, text

            result = tie_score(self)
        else:
            result = None
        return result


assert Game().score(True) == (2, "a\n            b")
assert Game().score(False) is None
