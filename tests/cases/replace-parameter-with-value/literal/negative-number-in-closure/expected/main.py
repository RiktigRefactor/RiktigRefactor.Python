def make_counter(start):
    step = -1
    def advance():
        nonlocal start
        start += step
        return start

    return advance


counter = make_counter(10)
assert counter() == 9
assert counter() == 8
assert make_counter(0)() == -1
