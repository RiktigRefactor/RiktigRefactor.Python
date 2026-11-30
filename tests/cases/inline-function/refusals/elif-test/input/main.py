def is_big(n):
    limit = 10
    return n > limit


def size(n):
    if n < 0:
        return "negative"
    elif is_big(n):  # |is_big
        return "big"
    return "small"


assert size(20) == "big"
