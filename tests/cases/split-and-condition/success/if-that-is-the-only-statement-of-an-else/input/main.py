def name(n):
    if n == 0:
        return "zero"
    else:
        if n > 0 and n % 2:  # |if
            return "odd"
    return "other"


assert [name(n) for n in (0, 1, 2, -1)] == ["zero", "odd", "other", "other"]
