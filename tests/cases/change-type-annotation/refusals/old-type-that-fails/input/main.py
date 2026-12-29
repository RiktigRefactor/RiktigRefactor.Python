try:

    def double(price: Money):  # |price
        return price * 2

except NameError:
    double = None

assert double is None
