class CountsTruthTests:
    def __init__(self):
        self.tests = 0

    def __bool__(self):
        self.tests += 1
        return False


class Bound:
    def __init__(self, result):
        self.result = result

    def __lt__(self, other):
        return self.result


def loops(low, middle, high):
    count = 0
    while low < middle < high:  # [low < middle < high]
        count += 1
    return count


result = CountsTruthTests()
assert loops(Bound(result), 1, 2) == 0
assert result.tests == 1
