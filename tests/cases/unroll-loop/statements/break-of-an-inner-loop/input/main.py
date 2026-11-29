def first_multiples():
    found = []
    for base in range(2, 4):  # |for
        for candidate in range(1, 100):
            if candidate % base == 0:
                found.append(candidate)
                break
    return found


assert first_multiples() == [2, 3]
