limit = 10
if 0:  # |if
    limit = 20


def read_limit():
    return limit


assert limit == 10
assert read_limit() == 10
