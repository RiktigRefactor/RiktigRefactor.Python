class Order:
    def total(self, price: object, tax: float = 0.25, *fees: object) -> object:  # |total
        return price * (1 + tax) + sum(fees)


assert Order().total(100, 0.5, 1) == 151
