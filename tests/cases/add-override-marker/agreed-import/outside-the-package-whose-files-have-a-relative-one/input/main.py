from shop.price import Price


class Rounded(Price):
    def total(self):  # |total
        return 2


assert Rounded().total() == 2 and repr(Rounded()) == "price"
