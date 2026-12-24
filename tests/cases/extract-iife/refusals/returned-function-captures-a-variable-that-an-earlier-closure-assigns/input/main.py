def make():
    rate = 1

    def set_rate(value):
        nonlocal rate
        rate = value

    setters.append(set_rate)
    # [
    def price(amount):
        return amount * rate

    return price
    # ]


setters = []
price = make()
setters[0](5)
assert price(2) == 10
