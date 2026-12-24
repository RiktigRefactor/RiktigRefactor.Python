def label(count):
    text = "none"
    def _extracted1(count, text):
        if count:
            text = "some"
            plural = count > 1
            if plural:
                return text + "s"
        return text
    return _extracted1(count, text)


assert label(0) == "none"
assert label(1) == "some"
assert label(2) == "somes"
