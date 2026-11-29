def pay(base, rate, hours):
    total = base + rate * hours  # [rate * hours]
    return total


assert pay(100, 20, 3) == 160
