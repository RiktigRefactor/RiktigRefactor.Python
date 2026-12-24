def tag(b, a):
    return lambda function: (a, b, function.__name__)


@tag(2, 1)
def tagged():
    pass


def main():
    pass


assert tagged == (1, 2, "tagged")
assert f"{tag(2, 1)(main)[:2]!r:>8}" == "  (1, 2)"
