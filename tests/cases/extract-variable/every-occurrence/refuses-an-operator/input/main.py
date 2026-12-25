class Counter:
    calls = 0

    def __mul__(self, other):
        self.calls += 1
        return self.calls


def total(price):
    first = price * 2  # [price * 2]
    return first, price * 2


assert total(Counter()) == (1, 2)
