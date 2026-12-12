def extracted(text):
    number = int(text)
    return number

def parse(text):
    number = 0
    try:
        number = extracted(text)
    except ValueError:
        pass
    return number


assert parse("12") == 12
assert parse("x") == 0
