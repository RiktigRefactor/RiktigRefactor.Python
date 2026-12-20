def both(first, second):
    return first and second


def check(first, second):
    if both(first, second):  # |both
        return "both"
    return "not both"


class CountsTruthTests:
    def __init__(self):
        self.tests = 0

    def __bool__(self):
        self.tests += 1
        return False


first = CountsTruthTests()
assert check(first, True) == "not both"
assert first.tests == 2
