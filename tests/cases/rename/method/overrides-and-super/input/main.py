class Item:
    def total(self):
        return 1

    def label(self):
        return f"{self.total()}"


class Book(Item):
    def total(self):  # |total
        return super().total() + 10


class SignedBook(Book):
    def total(self):
        return super(SignedBook, self).total() + 100


class Pen(Item):
    pass


assert [Item().label(), Book().label(), SignedBook().label(), Pen().label()] == ["1", "11", "111", "1"]
