def parse(text):
    try:
        # [
        value = int(text)
        return value + 1
        # ]
    except ValueError:
        return -1


assert [parse("7"), parse("x")] == [8, -1]
