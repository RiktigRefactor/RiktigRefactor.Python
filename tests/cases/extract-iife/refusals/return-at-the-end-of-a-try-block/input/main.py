def parse(text):
    try:
        # [
        if not text:
            return 0
        value = int(text)
        # ]
    except ValueError:
        value = -1
    return value


assert parse("") == 0
assert parse("7") == 7
assert parse("x") == -1
