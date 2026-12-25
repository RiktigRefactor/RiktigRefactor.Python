class Item:
    def amount(self):
        return 1

    def label(self):
        return str(self.amount())


class Book(Item):
    def amount(self):
        return super().amount() + 10


class SignedBook(Book):
    def amount(self):
        return super(SignedBook, self).amount() + 100


class Pen(Item):
    pass


assert [Item().label(), Book().label(), SignedBook().label(), Pen().label()] == ["1", "11", "111", "1"]
