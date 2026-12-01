def describe(n):
    parts = []
    if n < 0:
        parts.append("negative")
    elif n == 0:
        parts.append("zero")
    else:
        if n % 2:
            parts.append("odd")
        else:
            parts.append("even")
    parts.append("number")
    return " ".join(parts)


assert describe(-1) == "negative number"
assert describe(0) == "zero number"
assert describe(3) == "odd number"
assert describe(4) == "even number"
