import pricing
from math import floor


def rounded(price):  # |rounded
    return floor(price)


assert rounded(2.5) == 2
