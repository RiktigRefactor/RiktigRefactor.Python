def label(count):
    text = "none"
    # [
    if count:
        text = "some"
        plural = count > 1
        if plural:
            return text + "s"
    return text
    # ]


assert label(0) == "none"
assert label(1) == "some"
assert label(2) == "somes"
