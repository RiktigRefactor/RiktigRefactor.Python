class Game:
    def endgame(self, first):
        lead = 1
        return lead, first  # |lead

    def score(self, first):
        lead, result = self.endgame(first)
        return result


class Other(Game):
    def endgame(self, first):
        pair = 1, 2
        return pair


assert [Game().score(3), Other().score(3)] == [3, 2]
