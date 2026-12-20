calls = []


def double(number, times=1):
    return number * 2**times


def work(amount=1):
    calls.append(amount)


def describe(prefix):
    return f"{prefix}: real"


class Order:
    def __init__(self, lines):
        self.lines = lines

    def total(self, factor=1):
        return sum(self.lines) * factor
