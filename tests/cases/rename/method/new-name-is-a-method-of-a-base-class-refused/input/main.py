class Item:
    def amount(self):
        return 4


class Book(Item):
    def total(self):  # |total
        return 3


def show(item):
    return item.amount()


assert show(Book()) == 4
