def extracted(text):
    value = int(text)
    return value + 1

def parse(text):
    try:
        return extracted(text)
    except ValueError:
        return -1


assert [parse("7"), parse("x")] == [8, -1]
