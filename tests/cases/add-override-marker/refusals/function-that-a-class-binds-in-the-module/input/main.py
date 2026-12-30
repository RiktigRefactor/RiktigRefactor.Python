from _override import override


class Price:
    def total(self):
        return 1


class Rounded(Price):
    global total

    def total(self):  # |total
        return 2


assert Rounded().total() == 1 and total(None) == 2
