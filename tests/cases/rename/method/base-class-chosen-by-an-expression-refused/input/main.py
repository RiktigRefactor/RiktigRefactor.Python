class Item:
    def total(self):  # |total
        return 1

    def label(self):
        return self.total()


KINDS = [Item]


class Book(KINDS[0]):
    def total(self):
        return 2


assert Book().label() == 2
