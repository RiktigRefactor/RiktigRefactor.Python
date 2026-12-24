def tag(a, b):  # |tag
    return lambda function: (a, b, function.__name__)


@tag(1, 2)
def tagged():
    pass


def main():
    pass


assert tagged == (1, 2, "tagged")
assert f"{tag(1, 2)(main)[:2]!r:>8}" == "  (1, 2)"
