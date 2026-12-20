def extracted(text):
    number = int(text)
    ok = True
    return number, ok

def parse(text):
    number, ok = 0, False
    try:
        number, ok = extracted(text)
    except ValueError:
        pass
    return number, ok


assert parse("12") == (12, True)
assert parse("x") == (0, False)
