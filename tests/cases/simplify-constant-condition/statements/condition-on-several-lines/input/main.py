def flags():
    if (1 <  # |if
            2) and \
            "a" != "b":
        first = 1; second = 2
        return first + second


assert flags() == 3
