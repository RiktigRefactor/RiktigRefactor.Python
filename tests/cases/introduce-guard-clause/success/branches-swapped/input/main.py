def half(n):
    if not n % 2:  # |if
        result = n // 2
        return result
    else:
        raise ValueError(n)


assert half(4) == 2
try:
    half(3)
    raise AssertionError("expected ValueError")
except ValueError:
    pass
