from _override import override


class Price:
    def total(self):
        return 1


class Rounded(Price):
    def total(self):  # |total
        return 2

    double = total
    del total


assert (Rounded().total(), Rounded().double()) == (1, 2)
