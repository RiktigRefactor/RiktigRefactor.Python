class Item:
    def total(self):
        return 1


class Priced:
    def amount(self):
        return 2


class Book(Priced, Item):
    def show(self):
        return self.total()  # |total


assert Book().show() == 1
