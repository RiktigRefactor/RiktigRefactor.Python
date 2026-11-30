def factorial(n):
    return 1 if n <= 1 else n * factorial(n - 1)


def five():
    return factorial(5)  # |factorial


assert five() == 120
