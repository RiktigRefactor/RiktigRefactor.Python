def half(n):
    if not n % 2:
        result = n // 2
        return result
    raise ValueError(n)


assert half(4) == 2
try:
    half(3)
    raise AssertionError("expected ValueError")
except ValueError:
    pass
