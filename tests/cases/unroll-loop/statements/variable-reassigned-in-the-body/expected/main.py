def scaled():
    out = []
    value = 1
    value *= 10
    out.append(value)
    value = 2
    value *= 10
    out.append(value)
    return out, value


assert scaled() == ([10, 20], 20)
