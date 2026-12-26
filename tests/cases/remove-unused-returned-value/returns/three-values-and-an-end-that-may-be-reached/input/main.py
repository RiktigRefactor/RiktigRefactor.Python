def split(text):
    size = 0
    if text:
        return text[0], size, text[1:]  # |size


def shout(text):
    head, unused, tail = split(text)
    return head.upper() + tail


assert shout("abc") == "Abc"
try:
    shout("")
except TypeError:
    pass
else:
    raise AssertionError
