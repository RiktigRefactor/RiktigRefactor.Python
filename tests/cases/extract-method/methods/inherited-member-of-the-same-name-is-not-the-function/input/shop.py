from base import Item


class Sale(Item):
    def price(self, amount):
        return amount * 2 + 1  # [amount * 2]
