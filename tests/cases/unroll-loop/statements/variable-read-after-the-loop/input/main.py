def total_and_last():
    total = 0
    for index in range(3):  # |for
        total += index
    return total, index


assert total_and_last() == (3, 2)
