class Order:
    def total(self, price: float, tax: float = 0.25, *fees: float, rounded: bool = True, **extra: "object") -> float:
        amount = price * (1 + tax) + sum(fees)
        return round(amount) if rounded else amount


assert Order().total(100, 0.5, 1) == 151
