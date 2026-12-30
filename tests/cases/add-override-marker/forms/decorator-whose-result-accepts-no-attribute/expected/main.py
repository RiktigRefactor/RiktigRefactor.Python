from typing import override


class Frozen:
    def __init__(self, method):
        object.__setattr__(self, "method", method)

    def __setattr__(self, name, value):
        raise ValueError(name)

    def __get__(self, instance, owner):
        return self.method.__get__(instance, owner)


class Price:
    def total(self):
        return 1


class Rounded(Price):
    @Frozen
    @override
    def total(self):
        return 2


assert Rounded().total() == 2
