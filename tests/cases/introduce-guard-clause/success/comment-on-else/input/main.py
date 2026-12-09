def half(n):
    if n % 2 == 0:  # |if
        return n // 2
    else:  # odd numbers cannot be halved
        raise ValueError(n)


assert half(4) == 2
try:
    half(3)
    raise AssertionError("expected ValueError")
except ValueError:
    pass
