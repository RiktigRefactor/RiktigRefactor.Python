class CountsTruthTests:
    def __init__(self):
        self.tests = 0

    def __bool__(self):
        self.tests += 1
        return False


def either(first, second):
    return first or second

def pick(first, second):
    chosen = either(first, second)
    return chosen


first = CountsTruthTests()
assert pick(first, "second") == "second"
assert first.tests == 1
