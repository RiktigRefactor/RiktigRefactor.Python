def total(price):
    def scaled(value, factor):
        return value * factor

    return (lambda scaled, price: scaled(price, factor=2))(scaled, price) + 1


assert total(3) == 7
