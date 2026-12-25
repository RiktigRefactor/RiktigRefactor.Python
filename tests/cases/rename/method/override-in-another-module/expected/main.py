from base import Item


class Book(Item):
    def amount(self):
        return 11


assert Book().label() == "11"
assert Item().label() == "1"
