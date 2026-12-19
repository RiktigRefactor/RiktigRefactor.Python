def parse(text):
    number, ok = 0, False
    try:
        def _extracted1(text):
            number = int(text)
            ok = True
            return number, ok
        number, ok = _extracted1(text)
    except ValueError:
        pass
    return number, ok


assert parse("12") == (12, True)
assert parse("x") == (0, False)
