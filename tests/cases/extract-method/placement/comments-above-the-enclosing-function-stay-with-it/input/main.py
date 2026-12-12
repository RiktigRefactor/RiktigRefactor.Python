import math

# Prices are in cents.
# Rounds up.
def price(amount, rate):
    return math.ceil(amount * rate)  # [amount * rate]


assert price(10, 1.25) == 13
