def name(n):
    if n == 0:
        return "zero"
    elif n > 0 and n % 2:  # |elif
        return "odd"
    else:
        return "other"


assert [name(n) for n in (0, 1, 2, -1)] == ["zero", "odd", "other", "other"]
