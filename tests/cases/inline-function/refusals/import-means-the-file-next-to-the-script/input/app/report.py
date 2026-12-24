from prices import difference


def report():
    result = difference(1, 2)  # |difference
    return result


assert report() == -1
