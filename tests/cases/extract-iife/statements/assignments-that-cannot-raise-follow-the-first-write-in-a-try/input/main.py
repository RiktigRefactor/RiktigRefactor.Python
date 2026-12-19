def parse(text):
    number, ok = 0, False
    try:
        # [
        number = int(text)
        ok = True
        # ]
    except ValueError:
        pass
    return number, ok


assert parse("12") == (12, True)
assert parse("x") == (0, False)
