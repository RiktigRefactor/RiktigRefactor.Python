class Item:
    def __init__(self):
        self.price = 1

    def total(self):  # |total
        return self.price


class Book(Item):
    def __init__(self):
        Item.__init__(self)
        self.price += 10

    def total(self):
        return Item.total(self) * 2


assert Book().total() == 22
assert Item.total(Book()) == 11
