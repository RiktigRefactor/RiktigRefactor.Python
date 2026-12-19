limit = 10


def local_limit():
    # [
    limit: int
    first = 1
    # ]
    try:
        return first, limit
    except UnboundLocalError:
        return "unbound"


print(local_limit())
assert local_limit() == "unbound"
