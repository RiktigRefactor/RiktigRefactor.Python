def parse(text):
    try:
        def _extracted1(text):
            value = int(text)
            return value + 1
        return _extracted1(text)
    except ValueError:
        return -1


assert [parse("7"), parse("x")] == [8, -1]
