def lead(first, second):
    difference = (first - second)  # |difference
    return abs(difference) + (first)


assert lead(2, 5) == 5
