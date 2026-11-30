def half(n):
    if n % 2 == 0:
        return n // 2
    # odd numbers cannot be halved
    raise ValueError(n)


assert half(4) == 2
