class Words(list):
    def longer_than(self, limit):  # |limit
        return [w for w in self if len(w) > limit]


size = 1
assert Words(["a", "bb"]).longer_than(size) == ["bb"]
