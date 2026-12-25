class Item:
    def __init__(self):
        self.price = 1

    def amount(self):
        return self.price


class Book(Item):
    def __init__(self):
        Item.__init__(self)
        self.price += 10

    def amount(self):
        return Item.amount(self) * 2


assert Book().amount() == 22
assert Item.amount(Book()) == 11
