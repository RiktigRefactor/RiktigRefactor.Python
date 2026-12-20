class Words(list):
    def longer_than(self, size):
        return [w for w in self if len(w) > size]


size = 1
assert Words(["a", "bb"]).longer_than(size) == ["bb"]
