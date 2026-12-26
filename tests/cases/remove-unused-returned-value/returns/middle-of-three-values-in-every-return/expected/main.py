def split(text):
    size = 0
    if not text:
        return "", ""
    size = 1
    return text[0], text[1:]


def shout(text):
    head, tail = split(text)
    return head.upper() + tail


split("statement")
assert [shout(""), shout("abc")] == ["", "Abc"]
