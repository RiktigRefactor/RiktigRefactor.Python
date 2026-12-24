def taxes(price, shipping):
    return price * 2 + 2 * shipping  # [2] # additionalOccurrences: [2]#2


def tax(price):
    return price * 2  # additionalOccurrences: [2]


assert taxes(1, 2) == 6
assert tax(4) == 8
