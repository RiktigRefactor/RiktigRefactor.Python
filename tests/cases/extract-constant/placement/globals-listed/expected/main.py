LIMIT = 10


def limit():
    return LIMIT


assert limit() == 10
assert "limit" in sorted(globals())
