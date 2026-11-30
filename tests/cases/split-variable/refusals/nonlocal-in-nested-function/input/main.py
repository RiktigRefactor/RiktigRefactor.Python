def f():
    count = 0
    count = 5  # |count

    def bump():
        nonlocal count
        count += 1

    bump()
    return count


assert f() == 6
