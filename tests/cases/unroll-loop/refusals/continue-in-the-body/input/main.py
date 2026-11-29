def odd_ones():
    out = []
    for number in range(4):  # |for
        if number % 2 == 0:
            continue
        out.append(number)
    return out


assert odd_ones() == [1, 3]
