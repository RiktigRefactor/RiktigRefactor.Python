def nothing():
    if 0:  # |if
        return 1


class Empty:
    pass


assert nothing() is None
