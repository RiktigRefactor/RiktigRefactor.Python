class Kind:
    def __init__(self, truth):
        self.truth = truth

    def __bool__(self):
        calls.append(self.truth)
        return self.truth


calls = []


def cost(first, second):
    if not (True and (first or second)) and first:  # |if
        return 0
    else:
        return 35


results = [cost(Kind(a), Kind(b)) for a in (True, False) for b in (True, False)]
assert (results, calls) == ([35, 35, 35, 35], [True, True, False, True, False, False, False])
