def nothing():
    return None


def first(value):
    return nothing()or value  # |nothing


assert first(5) == 5
