def adder(n):
    return lambda x=n + 1: x + 1  # [n + 1]


assert adder(1)() == 3
