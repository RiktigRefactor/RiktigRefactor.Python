def collect():
    out = []
    value = 1000
    out.append(value)
    value = 1001
    out.append(value)
    return out


assert collect() == [1000, 1001]
