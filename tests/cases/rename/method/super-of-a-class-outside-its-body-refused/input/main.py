class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


class Book(Order):
    pass


class Stub:
    def total(self):
        return 5


assert super(Book, Book).label(Stub()) == 5
