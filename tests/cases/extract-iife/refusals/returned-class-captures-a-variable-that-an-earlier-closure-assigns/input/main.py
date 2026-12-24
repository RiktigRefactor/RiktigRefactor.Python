def make():
    rate = 1

    def set_rate(value):
        nonlocal rate
        rate = value

    setters.append(set_rate)
    # [
    class Price:
        def of(self, amount):
            return amount * rate

    return Price
    # ]


setters = []
price = make()()
setters[0](5)
assert price.of(2) == 10
