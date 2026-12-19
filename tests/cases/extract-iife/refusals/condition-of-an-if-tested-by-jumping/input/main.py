class CountsTruthTests:
    def __init__(self):
        self.tests = 0

    def __bool__(self):
        self.tests += 1
        return False


def both(first, second):
    if first and second:  # [first and second]
        return "both"
    return "not both"


first = CountsTruthTests()
assert both(first, True) == "not both"
assert first.tests == 1
