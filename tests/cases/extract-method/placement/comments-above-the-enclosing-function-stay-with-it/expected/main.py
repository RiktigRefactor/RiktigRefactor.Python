import math

def total_of(amount, rate):
    return amount * rate

# Prices are in cents.
# Rounds up.
def price(amount, rate):
    return math.ceil(total_of(amount, rate))


assert price(10, 1.25) == 13
