def first_multiples():
    found = []
    base = 2
    for candidate in range(1, 100):
        if candidate % base == 0:
            found.append(candidate)
            break
    base = 3
    for candidate in range(1, 100):
        if candidate % base == 0:
            found.append(candidate)
            break
    return found


assert first_multiples() == [2, 3]
