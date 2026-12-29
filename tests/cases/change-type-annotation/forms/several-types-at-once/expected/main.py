class Order:
    def total(self, price: float, tax: float = 0.25, *fees: float) -> float:
        return price * (1 + tax) + sum(fees)


assert Order().total(100, 0.5, 1) == 151
