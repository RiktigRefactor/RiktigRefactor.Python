def total(rate, rates):
    unit = rate
    first = unit + 1
    nested = [rate * 2 for rate in rates]

    def double(rate):
        return rate * 2

    return first, nested, double(5), "rate"  # not a rate


assert total(1, [2, 3]) == (2, [4, 6], 10, "ra" + "te")
