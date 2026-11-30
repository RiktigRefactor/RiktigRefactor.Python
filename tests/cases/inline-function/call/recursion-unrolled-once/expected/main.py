def factorial(n):
    return 1 if n <= 1 else n * factorial(n - 1)


def five():
    n = 5
    return 1 if n <= 1 else n * factorial(n - 1)


assert five() == 120
