def parse(text, flag):
    number, copied = 0, None
    try:
        # [
        if flag:
            marker = 1
        number = int(text)
        copied = marker
        # ]
    except (ValueError, UnboundLocalError):
        pass
    return number, copied


assert parse("12", True) == (12, 1)
assert parse("12", False) == (12, None)
