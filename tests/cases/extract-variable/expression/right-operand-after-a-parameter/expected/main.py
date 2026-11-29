def pay(base, rate, hours):
    overtime = rate * hours
    total = base + overtime
    return total


assert pay(100, 20, 3) == 160
