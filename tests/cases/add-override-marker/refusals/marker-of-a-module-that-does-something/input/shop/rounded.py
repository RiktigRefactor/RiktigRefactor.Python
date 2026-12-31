class Price:
    def __repr__(self):
        return "price"

    def total(self):
        return 1


class Rounded(Price):
    def total(self):  # |total
        return 2


assert Rounded().total() == 2
