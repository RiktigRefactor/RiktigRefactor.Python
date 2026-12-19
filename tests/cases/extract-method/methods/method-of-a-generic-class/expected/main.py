def doubled(amount):
    return amount * 2

class Box[T]:
    def price(self, amount):
        return doubled(amount) + 1


assert Box().price(4) == 9
