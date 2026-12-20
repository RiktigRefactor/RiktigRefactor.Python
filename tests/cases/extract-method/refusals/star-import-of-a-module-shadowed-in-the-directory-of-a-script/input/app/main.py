def price(amount):
    return amount * 2 + 1  # [amount * 2]


from pricing import *

result = price(4)
assert result == 9
