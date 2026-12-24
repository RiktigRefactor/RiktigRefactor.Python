seen = []


class Markers:
    def __class_getitem__(cls, item):
        seen.append(item)
        return cls


def tag(text, marker: Markers[1]):  # |marker
    return marker + text


assert tag("a", "*") == "*a"
tag.__annotations__
assert seen == [1]
