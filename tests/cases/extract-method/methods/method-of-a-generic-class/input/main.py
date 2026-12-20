class Box[T]:
    def price(self, amount):
        return amount * 2 + 1  # [amount * 2]


assert Box().price(4) == 9
