class CountsTruthTests:
    def __init__(self):
        self.tests = 0

    def __bool__(self):
        self.tests += 1
        return False


def pick(first, second):
    chosen = first or second  # [first or second]
    return chosen


first = CountsTruthTests()
assert pick(first, "second") == "second"
assert first.tests == 1
