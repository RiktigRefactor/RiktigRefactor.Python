def double(function):
    function.__closure__[0].cell_contents *= 2
    return 0


def total():
    count = 1

    def read():
        return count

    return double(read) + count  # [double(read) + count]


assert total() == 2
