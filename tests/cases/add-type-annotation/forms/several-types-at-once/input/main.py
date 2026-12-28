class Order:
    def total(self, price, tax=0.25, *fees, rounded = True, **extra):  # |total
        amount = price * (1 + tax) + sum(fees)
        return round(amount) if rounded else amount


assert Order().total(100, 0.5, 1) == 151
