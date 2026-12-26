class Answer:
    asked = 0

    def __bool__(self):
        self.asked += 1
        return False


def choose(first, second):
    if first and second:  # [first and second]
        return 1
    return 2


answer = Answer()
assert [choose(answer, 1), answer.asked] == [2, 1]
