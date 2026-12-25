def count(*values):
    return len(values)


def total():
    pair = 1, 2  # |pair
    return count(pair)


assert total() == 1
