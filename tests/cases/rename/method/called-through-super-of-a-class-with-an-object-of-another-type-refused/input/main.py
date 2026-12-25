class Stub:
    def total(self):
        return 5


class Item:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


class Book(Item):
    @classmethod
    def show(cls, item):
        return super().label(item)


assert Book.show(Stub()) == 5
