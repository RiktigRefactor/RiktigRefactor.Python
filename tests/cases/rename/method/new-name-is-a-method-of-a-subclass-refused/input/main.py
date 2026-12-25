class Item:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


class Book(Item):
    def amount(self):
        return 4


assert Book().label() == 3
