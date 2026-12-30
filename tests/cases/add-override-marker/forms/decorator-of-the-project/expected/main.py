from _override import override


calls = []


def logged(method):
    calls.append((method.__name__, type(method).__name__))
    return method


class Price:
    def total(self):
        return 1


class Rounded(Price):
    @logged
    @override
    def total(self):
        return 2


assert Rounded().total() == 2
assert calls == [("total", "function")]
