def check(text):
    return bool(text) and len(text) > 1 and len(text)  # [len(text)]#2


assert check("ab") == 2
assert check(None) is False
