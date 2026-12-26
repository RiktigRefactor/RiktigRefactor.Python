def split(text):
    size = 0
    if text:
        return text[0], text[1:]


def shout(text):
    head, tail = split(text)
    return head.upper() + tail


assert shout("abc") == "Abc"
try:
    shout("")
except TypeError:
    pass
else:
    raise AssertionError
