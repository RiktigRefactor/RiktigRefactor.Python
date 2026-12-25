def count(*values):
    return len(values)


def total():
    return count((1, 2))


assert total() == 1
