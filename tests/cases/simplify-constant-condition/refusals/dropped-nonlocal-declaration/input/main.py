def counter():
    count = 0

    def bump():
        if 0:  # |if
            nonlocal count
        count = 1

    bump()
    return count


assert counter() == 1
