def split(text):
    size = 0
    if not text:
        return "", size, ""
    size = 1
    return text[0], size, text[1:]  # |size


def shout(text):
    head, unused, tail = split(text)
    return head.upper() + tail


split("statement")
assert [shout(""), shout("abc")] == ["", "Abc"]
