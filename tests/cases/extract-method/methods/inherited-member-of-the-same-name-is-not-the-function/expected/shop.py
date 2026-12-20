from base import Item


def doubled(amount):
    return amount * 2

class Sale(Item):
    def price(self, amount):
        return doubled(amount) + 1
