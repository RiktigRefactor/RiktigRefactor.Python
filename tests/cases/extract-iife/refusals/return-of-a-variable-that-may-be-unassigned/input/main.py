def label(count):
    if count:
        text = "some"
    # [
    if count:
        return text
    return "none"
    # ]


assert label(1) == "some"
assert label(0) == "none"
