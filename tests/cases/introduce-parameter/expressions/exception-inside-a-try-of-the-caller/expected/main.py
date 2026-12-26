def parse(text, value):
    number = value
    return number * 2


def parsed(text):
    try:
        return parse(text, int(text))
    except ValueError:
        return None


assert [parsed("4"), parsed("four")] == [8, None]
