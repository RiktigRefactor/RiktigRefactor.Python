def total(price):
    def scaled(value, factor):
        return value * factor

    return scaled(price, factor=2) + 1  # [scaled(price, factor=2)]


assert total(3) == 7
