def scaled():
    out = []
    for value in range(1, 3):  # |for
        value *= 10
        out.append(value)
    return out, value


assert scaled() == ([10, 20], 20)
