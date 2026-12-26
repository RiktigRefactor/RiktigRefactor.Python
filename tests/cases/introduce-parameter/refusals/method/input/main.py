class Order:
    def total(self, price):
        return price + 5  # [5]


assert Order().total(1) == 6
