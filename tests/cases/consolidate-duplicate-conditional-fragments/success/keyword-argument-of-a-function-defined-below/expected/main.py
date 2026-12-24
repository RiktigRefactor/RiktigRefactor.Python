def name(n):
    if n == 1:
        text = "one"
    else:
        text = "more"
    return label(text, suffix="!")


def label(text, suffix):
    return text + suffix


assert [name(n) for n in (1, 2)] == ["one!", "more!"]
