def parse(text):
    number = int(text)  # [int(text)]
    return number * 2


def parsed(text):
    try:
        return parse(text)
    except ValueError:
        return None


assert [parsed("4"), parsed("four")] == [8, None]
