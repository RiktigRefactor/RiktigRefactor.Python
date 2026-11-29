def counter():
    count = 0

    def bump():
        nonlocal count
        count += 1
        return 10

    return count + bump()  # [bump()]


assert counter() == 10
