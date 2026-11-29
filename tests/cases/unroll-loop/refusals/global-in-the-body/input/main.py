counter = 0


def bump():
    for index in range(2):  # |for
        global counter
        counter += index


bump()
assert counter == 1
