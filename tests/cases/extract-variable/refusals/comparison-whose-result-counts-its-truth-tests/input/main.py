tests = []


class Answer:
    def __bool__(self):
        tests.append("bool")
        return False


class Points:
    def __lt__(self, other):
        return Answer()


def score(first, second):
    if first < second and second:  # [first < second and second]
        return "ahead"
    return "behind"


assert score(Points(), 4) == "behind"
assert tests == ["bool"]
