class Order:
    int = "text"

    def total(self, price):  # |price
        return price


assert Order().total(1) == 1
