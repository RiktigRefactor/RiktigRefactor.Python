from _override import override


class Price:
    def __init__(self):
        self.__secret = 1

    def total(self):
        return self.__secret

    def __hide(self):
        return 1

    def name(self):
        return "price"


class Rounded(Price):
    def __init__(self):
        super().__init__()

    def __hide(self):
        return 2

    @override
    def name(self):
        return "rounded"

    @override
    def total(self):
        return super().total() + self.__hide()

    def discount(self):
        return 0


rounded = Rounded()
assert (rounded.name(), rounded.total(), rounded.discount()) == ("rounded", 3, 0)
