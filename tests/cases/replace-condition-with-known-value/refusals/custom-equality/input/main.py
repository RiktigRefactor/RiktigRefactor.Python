class Counter:
    count = 0

    def __eq__(self, other):
        self.count += 1
        return self.count == 1


def f(x):
    if x == 1:
        return x == 1  # [x == 1]
    return None


assert f(Counter()) is False
